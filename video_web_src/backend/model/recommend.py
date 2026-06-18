from pydantic import BaseModel


class CategoryWeightsForm(BaseModel):
    """카테고리 가중치 저장 요청. 길이/범위(15개, 0~10) 검증은 서비스가 수행한다."""

    weights: list[int]
