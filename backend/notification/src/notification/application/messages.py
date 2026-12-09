from notification.domain.video_record import Outcome, VideoRecord

# The reasons of `VideoFailed` (video_processing) in words for the author; one that is not here gets the message of the
# event as it came.
EXPLANATIONS = {
    "not_a_video": "The file is not a video that we can read.",
    "transcoding_failed": "We could not convert the video to a format that plays in the browser.",
    "too_long": "The video is too long.",
    "too_large": "The picture of the video is too large, or it has too many frames a second.",
    "source_missing": "The uploaded file was lost before we could process it.",
    "retries_exhausted": "We tried several times to process the video and it did not work.",
}


def explanation(record: VideoRecord) -> str:
    """Why a video failed, in words; the message of the event when the reason is not one of those we know."""
    return EXPLANATIONS.get(record.failure_reason or "", record.failure_message or "Something went wrong.")


def reset_email(link: str) -> tuple[str, str]:
    """The subject and the text of the email with the link to set a new password."""
    return (
        "Set a new password for my-tube",
        f"Somebody asked to set a new password for this account. To do it, open the link (it works once, for a short "
        f"time):\n\n{link}\n\nIf you did not ask, ignore this email: nothing changes until the link is used.",
    )


def email_for(record: VideoRecord) -> tuple[str, str]:
    """The subject and the text of the email that tells the author the result of the video."""
    if record.outcome == Outcome.READY:
        return (
            f'Your video "{record.title}" is ready',
            f'Your video "{record.title}" is ready to watch. It is in the feed now.',
        )
    return (
        f'Your video "{record.title}" could not be processed',
        f'We could not process your video "{record.title}". {explanation(record)} You can upload it again.',
    )
