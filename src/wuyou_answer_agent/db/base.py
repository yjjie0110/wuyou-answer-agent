"""SQLAlchemy 声明基类。

使用 SQLAlchemy 2.x 的 `DeclarativeBase` + `Mapped` 类型注解写法，
所有 ORM 模型继承 `Base`，Alembic 的 autogenerate 通过 `Base.metadata` 识别表结构。
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""
