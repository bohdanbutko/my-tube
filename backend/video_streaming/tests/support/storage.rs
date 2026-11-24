//! One real RustFS (the object storage of the stack) for all the tests of a test file, started once.

use aws_sdk_s3::config::{BehaviorVersion, Credentials, Region};
use aws_sdk_s3::primitives::ByteStream;
use std::sync::OnceLock;
use std::time::Duration;
use testcontainers::core::{IntoContainerPort, WaitFor};
use testcontainers::runners::AsyncRunner;
use testcontainers::{GenericImage, ImageExt};

pub const ACCESS_KEY: &str = "test-access-key";
pub const SECRET_KEY: &str = "test-secret-key";
pub const PROCESSED: &str = "processed-videos";
pub const RAW: &str = "raw-videos";

static ENDPOINT: OnceLock<String> = OnceLock::new();
static CONTAINER: OnceLock<String> = OnceLock::new();

/// `testcontainers` removes a container when its value is dropped, and this one lives until the test process ends: a
/// static is never dropped, so the container would stay behind after every run. This runs when the process exits.
#[dtor::dtor(unsafe)] // it runs when the process exits: the allocator and the standard library are still there
fn remove_the_container() {
    if let Some(id) = CONTAINER.get() {
        let _ = std::process::Command::new("docker")
            .args(["rm", "-f", id])
            .output();
    }
}

/// The address of the storage. The container lives in a thread of its own with its own runtime: every test has a
/// runtime of its own, and one that ends would take the container with it.
pub fn endpoint() -> &'static str {
    ENDPOINT.get_or_init(|| {
        let (sender, receiver) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let runtime = tokio::runtime::Runtime::new().unwrap();
            runtime.block_on(async move {
                let container = GenericImage::new("rustfs/rustfs", "1.0.1")
                    .with_exposed_port(9000.tcp())
                    .with_wait_for(WaitFor::seconds(1))
                    .with_env_var("RUSTFS_ADDRESS", ":9000")
                    .with_env_var("RUSTFS_VOLUMES", "/data")
                    .with_env_var("RUSTFS_ACCESS_KEY", ACCESS_KEY)
                    .with_env_var("RUSTFS_SECRET_KEY", SECRET_KEY)
                    .with_user("root") // the image runs as 10001, which cannot write into a fresh /data
                    .start()
                    .await
                    .expect("the storage container starts");
                CONTAINER.set(container.id().to_string()).unwrap();
                let host = container.get_host().await.unwrap();
                let port = container.get_host_port_ipv4(9000).await.unwrap();
                let endpoint = format!("http://{host}:{port}");
                wait_until_healthy(&endpoint).await;
                let client = client(&endpoint);
                for bucket in [PROCESSED, RAW] {
                    client.create_bucket().bucket(bucket).send().await.unwrap();
                }
                sender.send(endpoint).unwrap();
                std::future::pending::<()>().await; // keeps the container until the test process ends
                drop(container);
            });
        });
        receiver.recv().expect("the storage address")
    })
}

async fn wait_until_healthy(endpoint: &str) {
    for _ in 0..60 {
        if let Ok(response) = reqwest::get(format!("{endpoint}/health")).await
            && response.status().is_success()
        {
            return;
        }
        tokio::time::sleep(Duration::from_millis(500)).await;
    }
    panic!("the storage did not start");
}

pub fn client(endpoint: &str) -> aws_sdk_s3::Client {
    let config = aws_sdk_s3::Config::builder()
        .behavior_version(BehaviorVersion::latest())
        .endpoint_url(endpoint)
        .region(Region::new("us-east-1"))
        .credentials_provider(Credentials::new(ACCESS_KEY, SECRET_KEY, None, None, "test"))
        .force_path_style(true)
        .build();
    aws_sdk_s3::Client::from_conf(config)
}

pub async fn put(bucket: &str, key: &str, content_type: &str, body: Vec<u8>) {
    client(endpoint())
        .put_object()
        .bucket(bucket)
        .key(key)
        .content_type(content_type)
        .body(ByteStream::from(body))
        .send()
        .await
        .unwrap();
}
