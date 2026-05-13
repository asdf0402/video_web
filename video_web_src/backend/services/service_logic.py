from fastapi.responses import StreamingResponse


def get_video(video_id: str) -> StreamingResponse:
    # TODO: implement video file streaming from storage
    raise NotImplementedError(
        f"Video streaming not yet implemented (video_id={video_id!r})"
    )
