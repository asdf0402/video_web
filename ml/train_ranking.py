"""랭킹 DNN 학습(2016, Deep Neural Networks for YouTube Recommendations).

라벨: 시청기록의 position_sec(시청시간). 2016 논문의 가중 로지스틱 대신, 포트폴리오
단순화를 위해 log1p(시청시간) MSE 회귀로 학습한다(서빙은 이 점수를 그대로 video score로 쓰고,
거기에 카테고리 softmax 가중치를 곱한다). 입력 = item ⊕ user_base ⊕ 15차원 가중치(서빙과 동일).

저장물: ranking_model.pt. 실행(리포지토리 루트에서):
    python -m ml.train_ranking
"""

import os
from pathlib import Path

import torch
import torch.nn as nn

from video_web_src.backend.recommender import config, features
from video_web_src.backend.recommender.models import RankingDNN

from ml import data_extraction as extract

ARTIFACT_DIR = Path(os.getenv("RECOMMENDER_ARTIFACT_DIR", str(Path(__file__).resolve().parent / "artifacts")))


def _uniform_weights() -> list[int]:
    return [config.WEIGHT_DEFAULT] * config.ACTIVE_CATEGORY_COUNT


def build_training_data():
    conn = extract.get_pg_conn()
    try:
        videos = extract.extract_videos(conn)
        likes = extract.extract_likes(conn)
        weights_by_user = extract.extract_category_weights(conn)
    finally:
        conn.close()
    db = extract.get_mongo_db()
    history = extract.extract_watch_history(db)

    like_hist = extract.like_category_histograms(videos, likes)
    item_by_id = {}
    for _, v in videos.iterrows():
        item_by_id[v["video_id"]] = features.item_feature_vector(
            int(v["category_index"]), float(v["duration_sec"]), float(v["view_count"])
        )

    X, y = [], []
    for _, row in history.iterrows():
        uid, vid = row["user_id"], row["video_id"]
        if vid not in item_by_id:
            continue
        base = features.user_base_feature_vector(like_hist.get(uid, [0] * config.ACTIVE_CATEGORY_COUNT))
        weights = weights_by_user.get(uid, _uniform_weights())
        X.append(features.ranking_input(item_by_id[vid], base, weights))
        y.append(float(row["position_sec"]))
    return X, y


def train(epochs: int = 20, batch_size: int = 256, lr: float = 1e-3):
    X, y = build_training_data()
    if not X:
        raise SystemExit("학습할 시청기록이 없습니다.")

    X_t = features.to_tensor(X)
    y_t = torch.log1p(torch.tensor(y, dtype=torch.float32))  # 시청시간 → log1p 회귀 타깃

    model = RankingDNN()
    optim = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.MSELoss()

    model.train()
    for epoch in range(epochs):
        torch.manual_seed(epoch)
        perm = torch.randperm(len(X_t))
        epoch_loss = 0.0
        for start in range(0, len(X_t), batch_size):
            idx = perm[start:start + batch_size]
            pred = model(X_t[idx])
            loss = loss_fn(pred, y_t[idx])
            optim.zero_grad()
            loss.backward()
            optim.step()
            epoch_loss += loss.item()
        print(f"[ranking] epoch {epoch + 1}/{epochs} loss={epoch_loss:.4f}")

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), ARTIFACT_DIR / "ranking_model.pt")
    print(f"[ranking] saved ranking_model.pt → {ARTIFACT_DIR}")


if __name__ == "__main__":
    train()
