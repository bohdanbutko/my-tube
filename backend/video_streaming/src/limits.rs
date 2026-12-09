use futures_util::{Stream, StreamExt};
use std::sync::Arc;
use std::time::Duration;
use tokio::sync::{OwnedSemaphorePermit, Semaphore};

/// How much a service that streams files may be made to hold: a number of responses at once, and a time for each.
/// A client that reads slowly holds a connection and a stream from the storage for as long as it likes without them.
#[derive(Clone)]
pub struct StreamLimits {
    permits: Arc<Semaphore>,
    timeout: Duration,
}

impl StreamLimits {
    pub fn new(max_streams: usize, timeout: Duration) -> Self {
        Self {
            permits: Arc::new(Semaphore::new(max_streams)),
            timeout,
        }
    }

    /// `None` when the service already holds as many responses as it may.
    pub fn try_start(&self) -> Option<OwnedSemaphorePermit> {
        self.permits.clone().try_acquire_owned().ok()
    }

    /// The stream of a response: it keeps the place (`permit`) until the stream is dropped, and it is cut off when the
    /// time is over, so the answer ends short of its `Content-Length` and the connection is closed.
    pub fn guard<S: Stream>(
        &self,
        permit: OwnedSemaphorePermit,
        stream: S,
    ) -> impl Stream<Item = S::Item> + use<S> {
        stream
            .take_until(tokio::time::sleep(self.timeout))
            .map(move |item| {
                let _held = &permit;
                item
            })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use futures_util::stream::iter;

    #[test]
    fn no_more_responses_start_than_the_limit_and_a_finished_one_frees_its_place() {
        let limits = StreamLimits::new(2, Duration::from_secs(60));

        let first = limits.try_start().unwrap();
        let _second = limits.try_start().unwrap();
        assert!(limits.try_start().is_none());

        drop(first);
        assert!(limits.try_start().is_some());
    }

    #[tokio::test]
    async fn a_guarded_stream_keeps_its_place_until_it_is_dropped() {
        let limits = StreamLimits::new(1, Duration::from_secs(60));
        let stream = limits.guard(limits.try_start().unwrap(), iter([1, 2]));

        assert!(limits.try_start().is_none());
        assert_eq!(stream.collect::<Vec<_>>().await, [1, 2]);
        assert!(limits.try_start().is_some());
    }

    #[tokio::test(start_paused = true)]
    async fn a_guarded_stream_that_takes_longer_than_the_time_is_cut_off() {
        let limits = StreamLimits::new(1, Duration::from_secs(10));
        let slow = iter([1, 2, 3]).then(|n| async move {
            tokio::time::sleep(Duration::from_secs(4)).await;
            n
        });

        let got: Vec<_> = limits
            .guard(limits.try_start().unwrap(), slow)
            .collect()
            .await;

        assert_eq!(got, [1, 2]);
    }
}
