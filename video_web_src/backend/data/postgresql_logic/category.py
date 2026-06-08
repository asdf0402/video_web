from sqlmodel import Session, select

from ..postgresql_table.category_table import Category


def get_or_create_default_category(session: Session, name: str = "미분류") -> Category:
    category = session.exec(select(Category).where(Category.name == name)).first()
    if category is None:
        category = Category(name=name)
        session.add(category)
        session.flush()
    return category
