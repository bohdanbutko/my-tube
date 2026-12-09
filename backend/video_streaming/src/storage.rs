use crate::object_path::ObjectPath;
use aws_sdk_s3::config::{
    BehaviorVersion, Credentials, Region, retry::RetryConfig, timeout::TimeoutConfig,
};
use aws_sdk_s3::error::{ProvideErrorMetadata, SdkError};
use aws_sdk_s3::operation::get_object::GetObjectError;
use aws_sdk_s3::primitives::ByteStream;
use std::time::Duration;
use thiserror::Error;

const CONNECT_TIMEOUT: Duration = Duration::from_secs(3);
/// How long the storage may take to start answering (the body of a response has its own limit, `StreamLimits`): a
/// storage that took the connection and went silent must not hold a place of the service for ever.
const RESPONSE_TIMEOUT: Duration = Duration::from_secs(15);
const ATTEMPTS: u32 = 2; // a player asks again by itself: a short try is better than a long one

pub struct StoredObject {
    pub body: ByteStream,
    pub content_type: Option<String>,
    pub content_length: Option<i64>,
    pub etag: Option<String>,
    pub content_range: Option<String>, // there only when a part was asked for
}

pub enum Fetched {
    Found(Box<StoredObject>),
    NotModified,
}

#[derive(Debug, Error)]
pub enum StorageError {
    #[error("no such object")]
    NotFound,
    #[error("the range is beyond the end of the object")]
    RangeNotSatisfiable,
    #[error("the storage cannot be reached: {0}")]
    Unavailable(String),
}

/// The object storage over the S3 API (RustFS locally, S3-compatible storage elsewhere). Reads only.
pub struct ObjectStore {
    client: aws_sdk_s3::Client,
    timeout: Duration,
}

impl ObjectStore {
    pub fn new(endpoint: &str, access_key: &str, secret_key: &str) -> Self {
        let config = aws_sdk_s3::Config::builder()
            .behavior_version(BehaviorVersion::latest())
            .endpoint_url(endpoint)
            .region(Region::new("us-east-1")) // RustFS accepts any region, the signature only needs one
            .credentials_provider(Credentials::new(
                access_key, secret_key, None, None, "settings",
            ))
            .force_path_style(true) // no bucket subdomains on localhost
            .timeout_config(
                TimeoutConfig::builder()
                    .connect_timeout(CONNECT_TIMEOUT)
                    .build(),
            )
            .retry_config(RetryConfig::standard().with_max_attempts(ATTEMPTS))
            .build();
        Self {
            client: aws_sdk_s3::Client::from_conf(config),
            timeout: RESPONSE_TIMEOUT,
        }
    }

    pub fn with_timeout(self, timeout: Duration) -> Self {
        Self { timeout, ..self }
    }

    /// `range` and `if_none_match` are the headers of the request, passed on as they are: the storage decides.
    pub async fn get(
        &self,
        path: &ObjectPath,
        range: Option<&str>,
        if_none_match: Option<&str>,
    ) -> Result<Fetched, StorageError> {
        let request = self
            .client
            .get_object()
            .bucket(&path.bucket)
            .key(&path.key)
            .set_range(range.map(str::to_string))
            .set_if_none_match(if_none_match.map(str::to_string))
            .send();
        let answer = tokio::time::timeout(self.timeout, request)
            .await
            .map_err(|_| StorageError::Unavailable("the storage did not answer in time".into()))?;
        match answer {
            Ok(object) => Ok(Fetched::Found(Box::new(StoredObject {
                body: object.body,
                content_type: object.content_type,
                content_length: object.content_length,
                etag: object.e_tag,
                content_range: object.content_range,
            }))),
            Err(error) => classify(error),
        }
    }

    pub async fn is_up(&self) -> bool {
        self.client.list_buckets().send().await.is_ok()
    }
}

fn classify(error: SdkError<GetObjectError>) -> Result<Fetched, StorageError> {
    let status = error
        .raw_response()
        .map(|response| response.status().as_u16());
    let code = error.code().unwrap_or_default().to_string();
    match (status, code.as_str()) {
        (Some(304), _) => Ok(Fetched::NotModified),
        (Some(416), _) | (_, "InvalidRange") => Err(StorageError::RangeNotSatisfiable),
        (Some(404), _) | (_, "NoSuchKey" | "NoSuchBucket") => Err(StorageError::NotFound),
        _ => Err(StorageError::Unavailable(format!(
            "{}",
            aws_sdk_s3::error::DisplayErrorContext(&error)
        ))),
    }
}
