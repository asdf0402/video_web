from fastapi import APIRouter

from . import pages, auth, account, category, channel, playlist, video, recommend

router = APIRouter()
router.include_router(pages.router)
router.include_router(auth.router)
router.include_router(account.router)
router.include_router(category.router)
router.include_router(channel.router)
router.include_router(playlist.router)
router.include_router(video.router)
router.include_router(recommend.router)
