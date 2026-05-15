"""开放任务助手路由的逻辑测试。"""

import unittest

from backend.app.services.open_task_parser import build_hotel_keyword, detect_intents, extract_city


class AssistantRouteLogicTest(unittest.TestCase):
    def test_detect_intents_weather_and_hotel(self):
        intents = detect_intents("帮我看下深圳天气并推荐酒店")
        self.assertIn("weather", intents)
        self.assertIn("hotel", intents)

    def test_extract_city_from_query(self):
        city = extract_city("请查询上海未来三天天气")
        self.assertEqual(city, "上海")

    def test_extract_city_uses_preferred_city(self):
        city = extract_city("请查天气", preferred_city="广州")
        self.assertEqual(city, "广州")

    def test_extract_city_default_beijing(self):
        city = extract_city("帮我看看天气")
        self.assertEqual(city, "北京")

    def test_build_hotel_keyword_by_query(self):
        self.assertEqual(build_hotel_keyword("推荐经济酒店"), "经济型 酒店")
        self.assertEqual(build_hotel_keyword("想找豪华住宿"), "豪华 酒店")
        self.assertEqual(build_hotel_keyword("推荐民宿"), "民宿")
        self.assertEqual(build_hotel_keyword("帮我找酒店"), "酒店")

    def test_detect_intents_web_search(self):
        intents = detect_intents("搜索一下杭州最近旅游新闻")
        self.assertIn("web_search", intents)


if __name__ == "__main__":
    unittest.main()
