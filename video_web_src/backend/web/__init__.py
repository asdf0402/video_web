from fastapi import APIRouter

from . import pages, auth, account, channel, video, recommend

router = APIRouter()
router.include_router(pages.router)
router.include_router(auth.router)
router.include_router(account.router)
router.include_router(channel.router)
router.include_router(video.router)
router.include_router(recommend.router)
