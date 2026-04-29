"""本地知识库服务: 索引构建、检索与RAG上下文组装。"""

from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..config import get_settings


SUPPORTED_EXTENSIONS = {".md", ".txt", ".json", ".csv"}
logger = logging.getLogger(__name__)


@dataclass
class Chunk:
    """知识片段。"""

    chunk_id: str
    text: str
    source_path: str
    title: str
    updated_at: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "source_path": self.source_path,
            "title": self.title,
            "updated_at": self.updated_at,
        }


class KnowledgeBaseService:
    """本地知识库服务(优先向量检索,自动回退关键词检索)。"""

    def __init__(self):
        self.settings = get_settings()
        self.backend_root = Path(__file__).resolve().parents[2]
        self.kb_root = self.backend_root / self.settings.kb_path
        self.index_root = self.backend_root / self.settings.kb_index_path
        self.index_file = self.index_root / "kb_index.json"
        self.embedding_file = self.index_root / "kb_embeddings.json"
        self._chunks: List[Chunk] = []
        self._embeddings: List[List[float]] = []
        self._embedder = None
        self._embedder_ready = False
        logger.info(
            "初始化知识库服务: kb_root=%s index_root=%s embedding_enabled=%s embedding_model=%s",
            self.kb_root,
            self.index_root,
            self.settings.kb_use_embeddings,
            self.settings.kb_embedding_model,
        )
        self._load_index_if_exists()

    def reindex(self) -> Dict[str, Any]:
        """全量重建索引。"""
        logger.info("开始重建知识库索引: kb_root=%s", self.kb_root)
        self.kb_root.mkdir(parents=True, exist_ok=True)
        self.index_root.mkdir(parents=True, exist_ok=True)

        chunks = self._collect_chunks()
        embeddings: List[List[float]] = []
        vector_enabled = False
        logger.info("知识片段收集完成: chunk_count=%d", len(chunks))

        if chunks and self.settings.kb_use_embeddings and self._ensure_embedder():
            vector_enabled = True
            logger.info("开始向量化知识片段: chunk_count=%d", len(chunks))
            embeddings = self._embed_texts([chunk.text for chunk in chunks])
            logger.info("向量化完成: embedding_count=%d", len(embeddings))
        elif not self.settings.kb_use_embeddings:
            logger.warning("已禁用向量化配置(kb_use_embeddings=false),回退关键词检索")
        elif not chunks:
            logger.warning("未收集到可用知识片段,跳过向量化")
        else:
            logger.warning("Embedder不可用,回退关键词检索")

        index_payload = {
            "generated_at": datetime.now().isoformat(),
            "chunk_count": len(chunks),
            "vector_enabled": vector_enabled,
            "chunks": [chunk.to_dict() for chunk in chunks],
        }
        self.index_file.write_text(
            json.dumps(index_payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        if vector_enabled:
            self.embedding_file.write_text(
                json.dumps({"embeddings": embeddings}, ensure_ascii=False), encoding="utf-8"
            )
        elif self.embedding_file.exists():
            self.embedding_file.unlink()

        self._chunks = chunks
        self._embeddings = embeddings if vector_enabled else []
        logger.info(
            "索引重建完成: chunk_count=%d vector_enabled=%s index_file=%s",
            len(chunks),
            vector_enabled,
            self.index_file,
        )
        return {
            "chunk_count": len(chunks),
            "vector_enabled": vector_enabled,
            "kb_path": str(self.kb_root),
            "index_path": str(self.index_file),
        }

    def stats(self) -> Dict[str, Any]:
        """返回知识库统计。"""
        has_index = self.index_file.exists()
        generated_at = ""
        if has_index:
            try:
                payload = json.loads(self.index_file.read_text(encoding="utf-8"))
                generated_at = payload.get("generated_at", "")
            except Exception:
                generated_at = ""
        return {
            "kb_path": str(self.kb_root),
            "index_path": str(self.index_file),
            "index_exists": has_index,
            "chunk_count": len(self._chunks),
            "vector_enabled": bool(self._embeddings),
            "generated_at": generated_at,
        }

    def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        city: Optional[str] = None,
        scope: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """检索知识片段。"""
        self._load_index_if_exists()
        if not self._chunks or not query.strip():
            logger.warning(
                "检索跳过: has_chunks=%s query_empty=%s",
                bool(self._chunks),
                not query.strip(),
            )
            return []

        limit = top_k or self.settings.kb_top_k
        scope_set = {item.strip() for item in (scope or []) if item.strip()}
        query_embedding = self._embed_query(query) if self._embeddings else None
        logger.info(
            "执行知识检索: top_k=%d city=%s scope=%s use_vector=%s",
            limit,
            city or "-",
            sorted(scope_set) if scope_set else [],
            query_embedding is not None,
        )

        scored: List[Dict[str, Any]] = []
        for idx, chunk in enumerate(self._chunks):
            if city and city not in chunk.text and city not in chunk.source_path:
                continue
            if scope_set and not self._match_scope(chunk.source_path, scope_set):
                continue

            keyword_score = self._keyword_score(query, chunk.text)
            vector_score = 0.0
            if query_embedding is not None and idx < len(self._embeddings):
                vector_score = self._cosine(query_embedding, self._embeddings[idx])
                total_score = 0.75 * vector_score + 0.25 * keyword_score
            else:
                total_score = keyword_score

            scored.append(
                {
                    "chunk_id": chunk.chunk_id,
                    "title": chunk.title,
                    "source_path": chunk.source_path,
                    "text": chunk.text,
                    "score": round(total_score, 6),
                }
            )

        scored.sort(key=lambda x: x["score"], reverse=True)
        logger.info("检索完成: candidate_count=%d returned=%d", len(scored), min(len(scored), limit))
        return scored[:limit]

    def search_for_trip(self, request: Any, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """面向行程规划请求的检索封装。"""
        query_parts = [
            request.city,
            " ".join(request.preferences or []),
            request.accommodation,
            request.transportation,
            request.free_text_input or "",
        ]
        query = "\n".join([part for part in query_parts if part])
        return self.search(
            query=query,
            top_k=top_k or self.settings.kb_top_k,
            city=request.city,
            scope=request.kb_scope,
        )

    @staticmethod
    def format_for_prompt(chunks: List[Dict[str, Any]]) -> str:
        """格式化为可注入Prompt的文本。"""
        if not chunks:
            return "无可用私域知识。"
        lines: List[str] = []
        for idx, item in enumerate(chunks, start=1):
            lines.append(
                f"[KB#{idx}] source={item.get('source_path', '')}\n"
                f"{item.get('text', '')}"
            )
        return "\n\n".join(lines)

    def _collect_chunks(self) -> List[Chunk]:
        chunks: List[Chunk] = []
        file_count = 0
        chunk_size = max(120, self.settings.kb_chunk_size)
        overlap = min(max(0, self.settings.kb_chunk_overlap), chunk_size // 2)
        stride = max(1, chunk_size - overlap)

        for path in self.kb_root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            file_count += 1
            text = self._read_text(path)
            if not text.strip():
                continue

            rel_path = str(path.relative_to(self.kb_root))
            title = path.stem
            updated_at = datetime.fromtimestamp(path.stat().st_mtime).isoformat()
            normalized = self._normalize_text(text)
            start = 0
            piece_index = 0
            while start < len(normalized):
                piece = normalized[start : start + chunk_size].strip()
                if piece:
                    chunk_id = f"{rel_path}::chunk-{piece_index}"
                    chunks.append(
                        Chunk(
                            chunk_id=chunk_id,
                            text=piece,
                            source_path=rel_path,
                            title=title,
                            updated_at=updated_at,
                        )
                    )
                piece_index += 1
                start += stride
        logger.info(
            "切片完成: file_count=%d chunk_count=%d chunk_size=%d overlap=%d",
            file_count,
            len(chunks),
            chunk_size,
            overlap,
        )
        return chunks

    def _load_index_if_exists(self) -> None:
        if not self.index_file.exists():
            logger.info("索引文件不存在,等待首次重建: %s", self.index_file)
            return
        try:
            payload = json.loads(self.index_file.read_text(encoding="utf-8"))
            self._chunks = [
                Chunk(
                    chunk_id=item["chunk_id"],
                    text=item["text"],
                    source_path=item["source_path"],
                    title=item.get("title", ""),
                    updated_at=item.get("updated_at", ""),
                )
                for item in payload.get("chunks", [])
            ]
            if self.embedding_file.exists():
                emb_payload = json.loads(self.embedding_file.read_text(encoding="utf-8"))
                self._embeddings = emb_payload.get("embeddings", [])
            else:
                self._embeddings = []
            logger.info(
                "索引加载成功: chunk_count=%d embedding_count=%d vector_enabled=%s",
                len(self._chunks),
                len(self._embeddings),
                bool(self._embeddings),
            )
        except Exception:
            logger.exception("索引加载失败,将清空内存索引: %s", self.index_file)
            self._chunks = []
            self._embeddings = []

    def _ensure_embedder(self) -> bool:
        if self._embedder_ready:
            return self._embedder is not None
        self._embedder_ready = True
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._embedder = SentenceTransformer(self.settings.kb_embedding_model)
            logger.info("Embedder初始化成功: model=%s", self.settings.kb_embedding_model)
        except Exception:
            logger.exception(
                "Embedder初始化失败: model=%s,将回退关键词检索",
                self.settings.kb_embedding_model,
            )
            self._embedder = None
        return self._embedder is not None

    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not self._embedder:
            logger.warning("向量化跳过: embedder未初始化")
            return []
        vectors = self._embedder.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        logger.info("文本向量化成功: input_count=%d vector_count=%d", len(texts), len(vectors))
        return [list(map(float, item)) for item in vectors]

    def _embed_query(self, text: str) -> Optional[List[float]]:
        if not self._embeddings:
            return None
        if not self._ensure_embedder():
            return None
        vector = self._embed_texts([text])
        return vector[0] if vector else None

    @staticmethod
    def _normalize_text(text: str) -> str:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def _read_text(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return path.read_text(encoding="utf-8", errors="ignore")

    @staticmethod
    def _simple_tokens(text: str) -> List[str]:
        normalized = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text.lower())
        words = [w for w in normalized.split() if w]
        cjk_chars = re.findall(r"[\u4e00-\u9fff]", normalized)
        return words + cjk_chars

    def _keyword_score(self, query: str, text: str) -> float:
        query_tokens = set(self._simple_tokens(query))
        if not query_tokens:
            return 0.0
        text_tokens = set(self._simple_tokens(text))
        if not text_tokens:
            return 0.0
        overlap = len(query_tokens & text_tokens)
        return overlap / math.sqrt(len(query_tokens) * len(text_tokens))

    @staticmethod
    def _cosine(a: List[float], b: List[float]) -> float:
        if not a or not b or len(a) != len(b):
            return 0.0
        return sum(x * y for x, y in zip(a, b))

    @staticmethod
    def _match_scope(source_path: str, scope_set: set[str]) -> bool:
        path_parts = set(Path(source_path).parts)
        return bool(scope_set & path_parts)


_knowledge_base_service: Optional[KnowledgeBaseService] = None


def get_knowledge_base_service() -> KnowledgeBaseService:
    """获取知识库服务单例。"""
    global _knowledge_base_service
    if _knowledge_base_service is None:
        _knowledge_base_service = KnowledgeBaseService()
    return _knowledge_base_service

