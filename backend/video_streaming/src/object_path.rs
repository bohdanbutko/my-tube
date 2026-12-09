/// An object of the storage that this service may serve.
#[derive(Debug, PartialEq)]
pub struct ObjectPath {
    pub bucket: String,
    pub key: String,
}

#[derive(Debug, PartialEq)]
pub struct NotServed;

impl ObjectPath {
    /// `path` is what follows `/files/`: the bucket, a slash, and the key. Only the listed buckets are served, and a key
    /// is a plain list of names: no empty part, no `.` or `..`, no backslash or control character, so nothing in it can
    /// make the storage (or a proxy before it) read another object than the one the path names.
    pub fn parse(path: &str, buckets: &[String]) -> Result<Self, NotServed> {
        let (bucket, key) = path.split_once('/').ok_or(NotServed)?;
        if !buckets.iter().any(|allowed| allowed == bucket) {
            return Err(NotServed);
        }
        let is_a_plain_name = |part: &str| {
            !part.is_empty()
                && part != "."
                && part != ".."
                && !part.contains(|c: char| c == '\\' || c.is_control())
        };
        if !key.split('/').all(is_a_plain_name) {
            return Err(NotServed);
        }
        // A picture that a user sent and has not confirmed yet is not an avatar: nobody else is to see it.
        if key.starts_with("pending/") {
            return Err(NotServed);
        }
        Ok(Self {
            bucket: bucket.to_string(),
            key: key.to_string(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn buckets() -> Vec<String> {
        vec!["processed-videos".to_string()]
    }

    fn parse(path: &str) -> Result<ObjectPath, NotServed> {
        ObjectPath::parse(path, &buckets())
    }

    #[test]
    fn a_path_in_an_allowed_bucket_is_split_into_the_bucket_and_the_key() {
        let path = parse("processed-videos/01a1/hls/360p/segment_00000.ts").unwrap();

        assert_eq!(path.bucket, "processed-videos");
        assert_eq!(path.key, "01a1/hls/360p/segment_00000.ts");
    }

    #[test]
    fn what_is_on_its_way_and_not_confirmed_yet_is_not_served() {
        let buckets = vec!["avatars".to_string()];

        assert_eq!(
            ObjectPath::parse("avatars/pending/0191a0de", &buckets),
            Err(NotServed)
        );
        assert!(ObjectPath::parse("avatars/0191a0de/0191a0df", &buckets).is_ok());
    }

    #[test]
    fn a_bucket_that_is_not_allowed_is_not_served() {
        for path in [
            "raw-videos/v/source",
            "loki/index",
            "Processed-Videos/v/preview.jpg",
            "processed-videos-x/v",
        ] {
            assert_eq!(parse(path), Err(NotServed), "{path}");
        }
    }

    #[test]
    fn a_path_that_could_leave_the_folder_or_hide_a_part_is_not_served() {
        let cases = [
            "processed-videos/../raw-videos/v/source",
            "processed-videos/v/../../x",
            "processed-videos/v/./preview.jpg",
            "processed-videos//v/preview.jpg",
            "processed-videos/v//preview.jpg",
            "processed-videos/v/preview.jpg/",
            "processed-videos/v\\..\\x",
            "processed-videos/v/pre\0view.jpg",
            "/processed-videos/v/preview.jpg",
        ];
        for path in cases {
            assert_eq!(parse(path), Err(NotServed), "{path:?}");
        }
    }

    #[test]
    fn a_bucket_without_a_key_is_not_served() {
        for path in ["processed-videos", "processed-videos/", ""] {
            assert_eq!(parse(path), Err(NotServed), "{path:?}");
        }
    }

    #[test]
    fn a_dot_inside_a_name_is_fine() {
        assert!(parse("processed-videos/v/hls/master.m3u8").is_ok());
        assert!(parse("processed-videos/v/..hidden").is_ok());
    }
}
