"""추천 모델 정의(torch) — 학습(training/)과 서빙이 공유하는 단일 nn.Module 정의.

서빙은 여기 정의한 구조로 nn.Module을 만든 뒤 state_dict만 부어넣는다
(`load_state_dict`). 학습 스크립트도 같은 클래스를 import해 학습하므로, 저장된
가중치와 추론 시 구조가 항상 일치한다(드리프트 없음).

핵심: video_id/channel_id/category는 **학습되는 nn.Embedding**으로 표현한다(2019/2016
논문의 ID 임베딩). 검색(Two-Tower)은 video/channel/category 임베딩을 query/item 타워가
**공유**하고, 랭킹 DNN은 논문대로 **자체** 임베딩 테이블을 갖는다. 패딩 인덱스 0은
시청 시퀀스 padding과 미지(unknown) id에 쓰이며, padding_idx=0으로 0 임베딩이 된다.

torch는 이 모듈에서만(그리고 features/serving 내부에서만) import한다 — 웹 런타임은
서빙 fallback 경로에서 torch 없이도 동작해야 하므로, 상위 모듈은 이걸 지연 import한다.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F

from . import config


def _build_mlp(in_dim: int, hidden_dims: list[int], out_dim: int | None = None) -> nn.Sequential:
    """`in_dim → hidden_dims[...]( → out_dim)` MLP. 마지막 Linear 뒤에는 ReLU를 두지 않는다."""
    dims = list(hidden_dims)
    if out_dim is not None:
        dims = dims + [out_dim]
    layers: list[nn.Module] = []
    prev = in_dim
    for i, h in enumerate(dims):
        layers.append(nn.Linear(prev, h))
        if i < len(dims) - 1:
            layers.append(nn.ReLU())
        prev = h
    return nn.Sequential(*layers)


def _masked_mean(emb: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """시퀀스 임베딩 [B, L, D]을 mask [B, L]로 평균 풀링 → [B, D]. 빈 시퀀스는 0."""
    mask = mask.unsqueeze(-1)                       # [B, L, 1]
    summed = (emb * mask).sum(dim=1)                # [B, D]
    count = mask.sum(dim=1).clamp(min=1.0)          # [B, 1]
    return summed / count


class TwoTower(nn.Module):
    """검색(retrieval)용 Two-Tower(2019).

    video/channel/category 임베딩 테이블을 query/item 타워가 공유한다. item 임베딩과
    query 임베딩의 내적이 관련도 점수. 두 타워의 출력은 L2 정규화된다.
    """

    def __init__(self, num_videos: int, num_channels: int,
                 num_categories: int = config.ACTIVE_CATEGORY_COUNT,
                 hidden_dims: list[int] | None = None,
                 embedding_dim: int = config.EMBEDDING_DIM,
                 user_base_dim: int = config.USER_BASE_FEATURE_DIM,
                 weight_dim: int = config.CATEGORY_WEIGHT_DIM):
        super().__init__()
        hidden_dims = list(hidden_dims or config.TOWER_HIDDEN_DIMS[:-1]) + [embedding_dim]
        self.video_emb = nn.Embedding(num_videos, config.VIDEO_EMB_DIM, padding_idx=0)
        self.channel_emb = nn.Embedding(num_channels, config.CHANNEL_EMB_DIM, padding_idx=0)
        self.category_emb = nn.Embedding(num_categories, config.CATEGORY_EMB_DIM)
        # user_base/weight 차원은 기본값이 config과 동일 → 프로덕션 호출은 불변. 벤치마크가
        # 데이터셋 네이티브 카테고리 수로 덮어쓸 때만 query 타워 입력 폭이 바뀐다.
        query_input_dim = (
            config.VIDEO_EMB_DIM + config.CHANNEL_EMB_DIM + config.CATEGORY_EMB_DIM
            + config.SEED_NUMERIC_DIM + config.VIDEO_EMB_DIM + user_base_dim + weight_dim
        )
        self.item_net = _build_mlp(config.ITEM_TOWER_INPUT_DIM, hidden_dims)
        self.query_net = _build_mlp(query_input_dim, hidden_dims)

    def embed_items(self, video_idx, channel_idx, cat_idx, numeric) -> torch.Tensor:
        x = torch.cat([
            self.video_emb(video_idx),
            self.channel_emb(channel_idx),
            self.category_emb(cat_idx),
            numeric,
        ], dim=-1)
        return F.normalize(self.item_net(x), dim=-1)

    def embed_query(self, seed_video_idx, seed_channel_idx, seed_cat_idx, seed_numeric,
                    has_seed, hist_video_idx, hist_mask, user_base, weights) -> torch.Tensor:
        # seed 임베딩/수치는 has_seed(0/1)로 게이팅 → 홈 피드(zero-seed)는 0으로 무력화.
        seed = torch.cat([
            self.video_emb(seed_video_idx),
            self.channel_emb(seed_channel_idx),
            self.category_emb(seed_cat_idx),
        ], dim=-1) * has_seed
        seed_num = seed_numeric * has_seed
        hist_mean = _masked_mean(self.video_emb(hist_video_idx), hist_mask)
        x = torch.cat([seed, seed_num, hist_mean, user_base, weights], dim=-1)
        return F.normalize(self.query_net(x), dim=-1)


class RankingDNN(nn.Module):
    """랭킹 DNN(2016). 자체 video/channel/category 임베딩 보유(검색과 분리 학습).

    입력 = 후보 item(임베딩 ⊕ numeric) ⊕ history video_emb 평균 ⊕ user_base ⊕ 가중치
    → 스칼라 로짓(weighted LR; 서빙은 exp(logit)=기대 시청시간).
    """

    def __init__(self, num_videos: int, num_channels: int,
                 num_categories: int = config.ACTIVE_CATEGORY_COUNT,
                 hidden_dims: list[int] | None = None,
                 user_base_dim: int = config.USER_BASE_FEATURE_DIM,
                 weight_dim: int = config.CATEGORY_WEIGHT_DIM):
        super().__init__()
        hidden_dims = list(hidden_dims or config.RANKING_HIDDEN_DIMS)
        self.video_emb = nn.Embedding(num_videos, config.VIDEO_EMB_DIM, padding_idx=0)
        self.channel_emb = nn.Embedding(num_channels, config.CHANNEL_EMB_DIM, padding_idx=0)
        self.category_emb = nn.Embedding(num_categories, config.CATEGORY_EMB_DIM)
        # 기본값 = config → 프로덕션 불변. 벤치마크만 네이티브 카테고리 수로 입력 폭을 덮어쓴다.
        ranking_input_dim = (
            config.ITEM_TOWER_INPUT_DIM + config.VIDEO_EMB_DIM + user_base_dim + weight_dim
        )
        self.net = _build_mlp(ranking_input_dim, hidden_dims, out_dim=1)

    def forward(self, cand_video_idx, cand_channel_idx, cand_cat_idx, cand_numeric,
                hist_video_idx, hist_mask, user_base, weights) -> torch.Tensor:
        item = torch.cat([
            self.video_emb(cand_video_idx),
            self.channel_emb(cand_channel_idx),
            self.category_emb(cand_cat_idx),
            cand_numeric,
        ], dim=-1)
        hist_mean = _masked_mean(self.video_emb(hist_video_idx), hist_mask)
        x = torch.cat([item, hist_mean, user_base, weights], dim=-1)
        return self.net(x).squeeze(-1)
