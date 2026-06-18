"""추천 모델 정의(torch) — 학습(ml/)과 서빙이 공유하는 단일 nn.Module 정의.

서빙은 여기 정의한 구조로 nn.Module을 만든 뒤 state_dict만 부어넣는다
(`load_state_dict`). 학습 스크립트도 같은 클래스를 import해 학습하므로, 저장된
가중치와 추론 시 구조가 항상 일치한다(드리프트 없음).

torch는 이 모듈에서만(그리고 features/serving 내부에서만) import한다 — 웹 런타임은
서빙 fallback 경로에서 torch 없이도 동작해야 하므로, 상위 모듈은 이걸 지연 import한다.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F

from . import config


class ItemTower(nn.Module):
    """아이템(영상) 콘텐츠 피처 → L2 정규화 임베딩."""

    def __init__(self, in_dim: int = config.ITEM_FEATURE_DIM,
                 hidden_dim: int = config.TOWER_HIDDEN_DIM,
                 out_dim: int = config.EMBEDDING_DIM):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden_dim), nn.ReLU(),
            nn.Linear(hidden_dim, out_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return F.normalize(self.net(x), dim=-1)


class UserTower(nn.Module):
    """유저 피처(기본 피처 ⊕ 15차원 카테고리 가중치) → L2 정규화 임베딩."""

    def __init__(self, in_dim: int = config.USER_TOWER_INPUT_DIM,
                 hidden_dim: int = config.TOWER_HIDDEN_DIM,
                 out_dim: int = config.EMBEDDING_DIM):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden_dim), nn.ReLU(),
            nn.Linear(hidden_dim, out_dim),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return F.normalize(self.net(x), dim=-1)


class TwoTower(nn.Module):
    """검색(retrieval)용 Two-Tower(2019). user/item 임베딩의 내적이 관련도 점수."""

    def __init__(self, user_in_dim: int = config.USER_TOWER_INPUT_DIM,
                 item_in_dim: int = config.ITEM_FEATURE_DIM,
                 hidden_dim: int = config.TOWER_HIDDEN_DIM,
                 embedding_dim: int = config.EMBEDDING_DIM):
        super().__init__()
        self.user_tower = UserTower(user_in_dim, hidden_dim, embedding_dim)
        self.item_tower = ItemTower(item_in_dim, hidden_dim, embedding_dim)

    def forward(self, user_feats: torch.Tensor, item_feats: torch.Tensor):
        return self.user_tower(user_feats), self.item_tower(item_feats)


class RankingDNN(nn.Module):
    """랭킹 DNN(2016). 입력 = item ⊕ user_base ⊕ 15차원 가중치 → 스칼라 점수(예상 시청시간 로짓)."""

    def __init__(self, in_dim: int = config.RANKING_INPUT_DIM,
                 hidden_dim: int = config.RANKING_HIDDEN_DIM):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden_dim), nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim // 2), nn.ReLU(),
            nn.Linear(hidden_dim // 2, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).squeeze(-1)
