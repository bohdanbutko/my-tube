from dataclasses import dataclass
from uuid import UUID

from video_uploading.domain.upload import Upload


@dataclass(frozen=True)
class VideoUploaded:
    """The raw file of a video is whole in the storage. What the next services need to take the video from here."""

    video_id: UUID
    author_id: UUID
    title: str
    description: str
    content_type: str
    size: int
    object_key: str

    @classmethod
    def of(cls, upload: Upload) -> VideoUploaded:
        return cls(
            video_id=upload.id,
            author_id=upload.author_id,
            title=upload.title.value,
            description=upload.description.value,
            content_type=upload.content_type,
            size=upload.size,
            object_key=upload.object_key,
        )


@dataclass(frozen=True)
class ProcessingRetryRequested:
    """The author asks for the processing of a video that failed to be done again. The raw file and its details are in
    the upload that was told before; the services that read the topic know the video by its id."""

    video_id: UUID


type DomainEvent = VideoUploaded | ProcessingRetryRequested
