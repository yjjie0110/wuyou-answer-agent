"""数据库引擎与会话工厂（按需懒加载）。

设计说明：
- 使用 `lru_cache` 延迟创建 engine / sessionmaker，避免仅导入模块时就连接数据库；
- `pool_pre_ping=True` 在取连接前检查连接可用性，防止长连接被数据库断开后报错；
- `expire_on_commit=False` 让 commit 后的 ORM 对象仍可读取已加载字段。
"""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from wuyou_answer_agent.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """创建数据库引擎（pool_pre_ping 保证连接可用）。"""
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """创建 Session 工厂。"""
    return sessionmaker(bind=get_engine(), expire_on_commit=False)
