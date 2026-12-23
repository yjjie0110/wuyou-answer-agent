"""应用装配与基础路由测试（当前阶段仅网站在线咨询）。"""

from fastapi.testclient import TestClient

from wuyou_answer_agent.main import app


def test_healthz() -> None:
    """存活探针应返回 200 与 ok 状态。"""
    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_app_registers_web_chat_and_reserves_wechat() -> None:
    """当前只挂载网站聊天接口，微信路由仅预留不注册。"""
    client = TestClient(app)
    chat = client.post("/chat", json={"question": "你好", "session_id": "s1"})
    assert chat.status_code == 501

    wechat_get = client.get("/wechat")
    assert wechat_get.status_code == 404
    wechat_post = client.post("/wechat", content=b"<xml></xml>")
    assert wechat_post.status_code == 404
