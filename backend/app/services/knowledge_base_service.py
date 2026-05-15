"""本地知识库服务: 基于 LlamaIndex 的索引构建、检索与RAG上下文组装。"""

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
    """本地知识库服务(优先LlamaIndex向量检索,自动回退关键词检索)。"""

    def __init__(self):
        self.settings = get_settings()
        self.backend_root = Path(__file__).resolve().parents[2]
        self.kb_root = self.backend_root / self.settings.kb_path
        self.index_root = self.backend_root / self.settings.kb_index_path
        self.index_file = self.index_root / "kb_index.json"
        self.llama_persist_dir = self.index_root / "llama_index"

        self._chunks: List[Chunk] = []
        self._index = None
        self._retriever = None
        self._vector_enabled = False

        self._llama_ready = False
        self._document_cls = None
        self._vector_index_cls = None
        self._storage_context_cls = None
        self._sentence_splitter_cls = None
        self._load_index_from_storage_fn = None
        self._hf_embedding_cls = None
        self._embed_model = None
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
        self.llama_persist_dir.mkdir(parents=True, exist_ok=True)

        if not self._ensure_llama_core():
            logger.warning("LlamaIndex不可用，回退关键词检索切片。")
            self._chunks = self._collect_chunks_fallback()
            self._vector_enabled = False
            self._index = None
            self._retriever = None
            self._persist_index_metadata()
            return {
                "chunk_count": len(self._chunks),
                "vector_enabled": False,
                "kb_path": str(self.kb_root),
                "index_path": str(self.index_file),
            }

        documents = self._load_documents_for_llama()
        if not documents:
            logger.warning("知识库为空，已清空索引")
            self._chunks = []
            self._vector_enabled = False
            self._index = None
            self._retriever = None
            self._persist_index_metadata()
            return {
                "chunk_count": 0,
                "vector_enabled": False,
                "kb_path": str(self.kb_root),
                "index_path": str(self.index_file),
            }

        nodes = self._build_nodes_with_llama(documents)
        self._chunks = self._chunks_from_nodes(nodes)
        self._vector_enabled = bool(self.settings.kb_use_embeddings and self._ensure_embedder())
        self._index = None
        self._retriever = None

        if self._vector_enabled:
            self._build_and_persist_vector_index(nodes)
        else:
            logger.warning("向量检索未启用，将使用关键词检索。")

        self._persist_index_metadata()
        logger.info(
            "索引重建完成: chunk_count=%d vector_enabled=%s index_file=%s",
            len(self._chunks),
            self._vector_enabled,
            self.index_file,
        )
        return {
            "chunk_count": len(self._chunks),
            "vector_enabled": self._vector_enabled,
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
            "vector_enabled": self._vector_enabled,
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
        if not query.strip() or not self._chunks:
            logger.warning(
                "检索跳过: query_empty=%s has_chunks=%s",
                not query.strip(),
                bool(self._chunks),
            )
            return []

        limit = top_k or self.settings.kb_top_k
        scope_set = {item.strip() for item in (scope or []) if item.strip()}
        logger.info(
            "执行知识检索: top_k=%d city=%s scope=%s use_vector=%s",
            limit,
            city or "-",
            sorted(scope_set) if scope_set else [],
            bool(self._retriever),
        )

        if self._retriever:
            vector_results = self._search_by_vector(
                query=query,
                top_k=limit,
                city=city,
                scope_set=scope_set,
            )
            if vector_results:
                return vector_results
            logger.warning("向量检索为空，回退关键词检索。")

        return self._search_by_keyword(
            query=query,
            top_k=limit,
            city=city,
            scope_set=scope_set,
        )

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

    def _ensure_llama_core(self) -> bool:
        if self._llama_ready:
            return True
        try:
            from llama_index.core import Document, StorageContext, VectorStoreIndex, load_index_from_storage
            from llama_index.core.node_parser import SentenceSplitter
            from llama_index.embeddings.huggingface import HuggingFaceEmbedding

            self._document_cls = Document
            self._storage_context_cls = StorageContext
            self._vector_index_cls = VectorStoreIndex
            self._sentence_splitter_cls = SentenceSplitter
            self._load_index_from_storage_fn = load_index_from_storage
            self._hf_embedding_cls = HuggingFaceEmbedding
            self._llama_ready = True
            logger.info("LlamaIndex核心依赖初始化成功")
            return True
        except Exception:
            logger.exception("LlamaIndex依赖不可用，请先安装 llama-index 相关依赖")
            return False

    def _ensure_embedder(self) -> bool:
        if self._embedder_ready:
            return self._embed_model is not None
        self._embedder_ready = True

        if not self._ensure_llama_core():
            return False
        if not self.settings.kb_use_embeddings:
            return False

        try:
            self._embed_model = self._hf_embedding_cls(model_name=self.settings.kb_embedding_model)
            logger.info("LlamaIndex Embedding初始化成功: model=%s", self.settings.kb_embedding_model)
        except Exception:
            logger.exception(
                "LlamaIndex Embedding初始化失败: model=%s，将回退关键词检索",
                self.settings.kb_embedding_model,
            )
            self._embed_model = None
        return self._embed_model is not None

    def _load_documents_for_llama(self) -> List[Any]:
        documents: List[Any] = []
        for path in self.kb_root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            text = self._normalize_text(self._read_text(path))
            if not text:
                continue

            rel_path = str(path.relative_to(self.kb_root))
            metadata = {
                "source_path": rel_path,
                "title": path.stem,
                "updated_at": datetime.fromtimestamp(path.stat().st_mtime).isoformat(),
            }
            documents.append(self._document_cls(text=text, metadata=metadata))

        logger.info("文档加载完成: doc_count=%d", len(documents))
        return documents

    def _build_nodes_with_llama(self, documents: List[Any]) -> List[Any]:
        chunk_size = max(120, self.settings.kb_chunk_size)
        chunk_overlap = min(max(0, self.settings.kb_chunk_overlap), chunk_size // 2)
        splitter = self._sentence_splitter_cls(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        nodes = splitter.get_nodes_from_documents(documents)
        logger.info(
            "LlamaIndex切片完成: chunk_count=%d chunk_size=%d overlap=%d",
            len(nodes),
            chunk_size,
            chunk_overlap,
        )
        return nodes

    def _build_and_persist_vector_index(self, nodes: List[Any]) -> None:
        try:
            self._index = self._vector_index_cls(nodes=nodes, embed_model=self._embed_model)
            self._retriever = self._index.as_retriever(
                similarity_top_k=max(20, self.settings.kb_top_k * 4)
            )
            self._index.storage_context.persist(persist_dir=str(self.llama_persist_dir))
            logger.info("LlamaIndex向量索引持久化成功: %s", self.llama_persist_dir)
        except Exception:
            logger.exception("构建LlamaIndex向量索引失败，回退关键词检索")
            self._index = None
            self._retriever = None
            self._vector_enabled = False

    def _search_by_vector(
        self,
        query: str,
        top_k: int,
        city: Optional[str],
        scope_set: set[str],
    ) -> List[Dict[str, Any]]:
        try:
            raw_hits = self._retriever.retrieve(query)
        except Exception:
            logger.exception("LlamaIndex向量检索失败")
            return []

        results: List[Dict[str, Any]] = []
        for hit in raw_hits:
            node = getattr(hit, "node", None)
            if node is None:
                continue
            text = self._extract_node_text(node)
            source_path = str(getattr(node, "metadata", {}).get("source_path", ""))
            if not self._passes_filters(text=text, source_path=source_path, city=city, scope_set=scope_set):
                continue
            results.append(
                {
                    "chunk_id": getattr(node, "node_id", ""),
                    "title": str(getattr(node, "metadata", {}).get("title", "")),
                    "source_path": source_path,
                    "text": text,
                    "score": round(float(getattr(hit, "score", 0.0) or 0.0), 6),
                }
            )

        results.sort(key=lambda x: x["score"], reverse=True)
        logger.info("向量检索完成: candidate_count=%d returned=%d", len(results), min(len(results), top_k))
        return results[:top_k]

    def _search_by_keyword(
        self,
        query: str,
        top_k: int,
        city: Optional[str],
        scope_set: set[str],
    ) -> List[Dict[str, Any]]:
        scored: List[Dict[str, Any]] = []
        for chunk in self._chunks:
            if not self._passes_filters(
                text=chunk.text,
                source_path=chunk.source_path,
                city=city,
                scope_set=scope_set,
            ):
                continue

            score = self._keyword_score(query, chunk.text)
            scored.append(
                {
                    "chunk_id": chunk.chunk_id,
                    "title": chunk.title,
                    "source_path": chunk.source_path,
                    "text": chunk.text,
                    "score": round(score, 6),
                }
            )

        scored.sort(key=lambda x: x["score"], reverse=True)
        logger.info("关键词检索完成: candidate_count=%d returned=%d", len(scored), min(len(scored), top_k))
        return scored[:top_k]

    def _persist_index_metadata(self) -> None:
        payload = {
            "generated_at": datetime.now().isoformat(),
            "chunk_count": len(self._chunks),
            "vector_enabled": self._vector_enabled,
            "chunks": [item.to_dict() for item in self._chunks],
        }
        self.index_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _load_index_if_exists(self) -> None:
        if not self.index_file.exists():
            logger.info("索引文件不存在,等待首次重建: %s", self.index_file)
            return
        try:
            payload = json.loads(self.index_file.read_text(encoding="utf-8"))
            self._chunks = [
                Chunk(
                    chunk_id=item.get("chunk_id", ""),
                    text=item.get("text", ""),
                    source_path=item.get("source_path", ""),
                    title=item.get("title", ""),
                    updated_at=item.get("updated_at", ""),
                )
                for item in payload.get("chunks", [])
            ]
            self._vector_enabled = bool(payload.get("vector_enabled", False))

            if self._vector_enabled and self.llama_persist_dir.exists() and self._ensure_llama_core() and self._ensure_embedder():
                try:
                    storage_context = self._storage_context_cls.from_defaults(
                        persist_dir=str(self.llama_persist_dir)
                    )
                    self._index = self._load_index_from_storage_fn(
                        storage_context,
                        embed_model=self._embed_model,
                    )
                    self._retriever = self._index.as_retriever(
                        similarity_top_k=max(20, self.settings.kb_top_k * 4)
                    )
                except Exception:
                    logger.exception("加载LlamaIndex持久化索引失败，将回退关键词检索")
                    self._vector_enabled = False
                    self._index = None
                    self._retriever = None
            else:
                self._index = None
                self._retriever = None

            logger.info(
                "索引加载成功: chunk_count=%d vector_enabled=%s",
                len(self._chunks),
                self._vector_enabled and bool(self._retriever),
            )
        except Exception:
            logger.exception("索引加载失败,将清空内存索引: %s", self.index_file)
            self._chunks = []
            self._vector_enabled = False
            self._index = None
            self._retriever = None

    def _collect_chunks_fallback(self) -> List[Chunk]:
        chunks: List[Chunk] = []
        chunk_size = max(120, self.settings.kb_chunk_size)
        overlap = min(max(0, self.settings.kb_chunk_overlap), chunk_size // 2)
        stride = max(1, chunk_size - overlap)

        for path in self.kb_root.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            normalized = self._normalize_text(self._read_text(path))
            if not normalized:
                continue
            rel_path = str(path.relative_to(self.kb_root))
            title = path.stem
            updated_at = datetime.fromtimestamp(path.stat().st_mtime).isoformat()
            start = 0
            piece_index = 0
            while start < len(normalized):
                piece = normalized[start : start + chunk_size].strip()
                if piece:
                    chunks.append(
                        Chunk(
                            chunk_id=f"{rel_path}::chunk-{piece_index}",
                            text=piece,
                            source_path=rel_path,
                            title=title,
                            updated_at=updated_at,
                        )
                    )
                piece_index += 1
                start += stride
        return chunks

    def _chunks_from_nodes(self, nodes: List[Any]) -> List[Chunk]:
        result: List[Chunk] = []
        for node in nodes:
            metadata = getattr(node, "metadata", {}) or {}
            result.append(
                Chunk(
                    chunk_id=str(getattr(node, "node_id", "")),
                    text=self._extract_node_text(node),
                    source_path=str(metadata.get("source_path", "")),
                    title=str(metadata.get("title", "")),
                    updated_at=str(metadata.get("updated_at", "")),
                )
            )
        return result

    @staticmethod
    def _extract_node_text(node: Any) -> str:
        if hasattr(node, "get_content"):
            try:
                return str(node.get_content())
            except Exception:
                pass
        return str(getattr(node, "text", ""))

    @staticmethod
    def _passes_filters(text: str, source_path: str, city: Optional[str], scope_set: set[str]) -> bool:
        if city and city not in text and city not in source_path:
            return False
        if scope_set and not KnowledgeBaseService._match_scope(source_path, scope_set):
            return False
        return True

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

