use crate::authentication::AppState;
use crate::object_path::ObjectPath;
use crate::storage::{Fetched, StorageError};
use crate::token::Principal;
use axum::Json;
use axum::body::Body;
use axum::extract::{Path, State};
use axum::http::{HeaderMap, HeaderValue, StatusCode, header};
use axum::response::{IntoResponse, Response};
use serde_json::json;
use tokio_util::io::ReaderStream;

/// `GET /files/{bucket}/{key}`: an object of the storage, for whoever has a valid token (`Principal`).
pub async fn serve(
    State(state): State<AppState>,
    _principal: Principal,
    Path(path): Path<String>,
    headers: HeaderMap,
) -> Result<Response, FileError> {
    let path = ObjectPath::parse(&path, &state.buckets).map_err(|_| FileError::NotFound)?;
    let place = state.limits.try_start().ok_or(FileError::Busy)?;
    let asked = |name| headers.get(name).and_then(|value| value.to_str().ok());
    let (range, if_none_match) = (asked(header::RANGE), asked(header::IF_NONE_MATCH));

    let object = match state.store.get(&path, range, if_none_match).await? {
        Fetched::Found(object) => object,
        Fetched::NotModified => {
            let mut response = StatusCode::NOT_MODIFIED.into_response();
            if let Some(etag) = if_none_match.and_then(|etag| HeaderValue::from_str(etag).ok()) {
                response.headers_mut().insert(header::ETAG, etag);
            }
            return Ok(response);
        }
    };

    let status = if object.content_range.is_some() {
        StatusCode::PARTIAL_CONTENT
    } else {
        StatusCode::OK
    };
    let stream = ReaderStream::new(object.body.into_async_read());
    let mut response = Response::new(Body::from_stream(state.limits.guard(place, stream)));
    *response.status_mut() = status;
    let answer = response.headers_mut();
    let mut set = |name, value: Option<String>| {
        if let Some(value) = value.and_then(|value| HeaderValue::from_str(&value).ok()) {
            answer.insert(name, value);
        }
    };
    set(
        header::CONTENT_TYPE,
        Some(
            object
                .content_type
                .unwrap_or_else(|| "application/octet-stream".into()),
        ),
    );
    set(
        header::CONTENT_LENGTH,
        object.content_length.map(|length| length.to_string()),
    );
    set(header::ETAG, object.etag);
    set(header::CONTENT_RANGE, object.content_range);
    set(header::ACCEPT_RANGES, Some("bytes".into()));
    set(header::CACHE_CONTROL, Some(cache_control(&path.key).into()));
    Ok(response)
}

/// A manifest may be made again, so it is kept for a minute. The keys of everything else have the id of the video and of the
/// run of the worker in them (`video_processing`), and the file under a key does not change, so it is kept for good. `private`: a file is for whoever has a
/// token, and a cache that serves many people must not hand it to the others.
fn cache_control(key: &str) -> &'static str {
    if key.ends_with(".m3u8") {
        "private, max-age=60"
    } else {
        "private, max-age=31536000, immutable"
    }
}

pub enum FileError {
    NotFound,
    RangeNotSatisfiable,
    Unavailable,
    Busy,
}

impl From<StorageError> for FileError {
    fn from(error: StorageError) -> Self {
        match error {
            StorageError::NotFound => FileError::NotFound,
            StorageError::RangeNotSatisfiable => FileError::RangeNotSatisfiable,
            StorageError::Unavailable(problem) => {
                tracing::error!(%problem, "the storage cannot be reached");
                FileError::Unavailable
            }
        }
    }
}

impl IntoResponse for FileError {
    fn into_response(self) -> Response {
        let (status, detail) = match self {
            FileError::NotFound => (StatusCode::NOT_FOUND, "no such file"),
            FileError::RangeNotSatisfiable => (
                StatusCode::RANGE_NOT_SATISFIABLE,
                "the range is beyond the end of the file",
            ),
            FileError::Unavailable => (
                StatusCode::SERVICE_UNAVAILABLE,
                "the file cannot be had now",
            ),
            FileError::Busy => (
                StatusCode::SERVICE_UNAVAILABLE,
                "too many files are being sent now",
            ),
        };
        let mut response = (status, Json(json!({"detail": detail}))).into_response();
        if matches!(self, FileError::Busy) {
            response
                .headers_mut()
                .insert(header::RETRY_AFTER, HeaderValue::from_static("1"));
        }
        response
    }
}
