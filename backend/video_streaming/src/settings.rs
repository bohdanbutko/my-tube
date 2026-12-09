use axum::http::HeaderValue;
use std::net::SocketAddr;
use std::time::Duration;

/// A value that must not reach a log: its `Debug` says nothing about what it holds.
#[derive(PartialEq, Clone)]
pub struct Secret(String);

impl Secret {
    pub fn expose(&self) -> &str {
        &self.0
    }
}

impl From<&str> for Secret {
    fn from(value: &str) -> Self {
        Self(value.to_string())
    }
}

impl std::fmt::Debug for Secret {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str("Secret(***)")
    }
}

#[derive(Debug, PartialEq)]
pub struct Settings {
    pub bind_address: SocketAddr,
    pub cors_origins: Vec<String>,
    pub jwks_url: String,
    pub jwt_issuer: String,
    pub jwt_audience: String,
    pub storage_endpoint: String,
    pub storage_access_key: String,
    pub storage_secret_key: Secret,
    pub buckets: Vec<String>,
    pub max_streams: usize,
    pub stream_timeout: Duration,
}

#[derive(Debug, PartialEq)]
pub struct SettingsError(pub String);

impl Settings {
    pub fn from_env() -> Result<Self, SettingsError> {
        Self::from_lookup(|name| std::env::var(name).ok())
    }

    pub fn from_lookup(lookup: impl Fn(&str) -> Option<String>) -> Result<Self, SettingsError> {
        let bind_address =
            lookup("VIDEO_STREAMING_BIND_ADDRESS").unwrap_or_else(|| "0.0.0.0:8000".into());
        let cors_origins = lookup("VIDEO_STREAMING_CORS_ORIGINS").unwrap_or_else(|| "[]".into());
        let jwks_url = lookup("VIDEO_STREAMING_JWKS_URL")
            .ok_or_else(|| SettingsError("VIDEO_STREAMING_JWKS_URL is required".into()))?;
        let jwt_issuer =
            lookup("VIDEO_STREAMING_JWT_ISSUER").unwrap_or_else(|| "mytube-auth".into());
        let jwt_audience =
            lookup("VIDEO_STREAMING_JWT_AUDIENCE").unwrap_or_else(|| "mytube".into());
        let required =
            |name: &str| lookup(name).ok_or_else(|| SettingsError(format!("{name} is required")));
        let storage_endpoint = required("VIDEO_STREAMING_STORAGE_ENDPOINT")?;
        let storage_access_key = required("VIDEO_STREAMING_STORAGE_ACCESS_KEY")?;
        let storage_secret_key = required("VIDEO_STREAMING_STORAGE_SECRET_KEY")?;
        let buckets =
            lookup("VIDEO_STREAMING_BUCKETS").unwrap_or_else(|| r#"["processed-videos"]"#.into());
        let number = |name: &str, default: u64| -> Result<u64, SettingsError> {
            match lookup(name) {
                None => Ok(default),
                Some(value) => value
                    .parse::<u64>()
                    .ok()
                    .filter(|number| *number > 0)
                    .ok_or_else(|| SettingsError(format!("{name} must be a positive number"))),
            }
        };
        let max_streams = number("VIDEO_STREAMING_MAX_STREAMS", 256)?;
        let stream_timeout = number("VIDEO_STREAMING_STREAM_TIMEOUT_SECONDS", 300)?;
        let buckets: Vec<String> = serde_json::from_str(&buckets).map_err(|e| {
            SettingsError(format!("VIDEO_STREAMING_BUCKETS must be a JSON list: {e}"))
        })?;
        let cors_origins: Vec<String> = serde_json::from_str(&cors_origins).map_err(|e| {
            SettingsError(format!(
                "VIDEO_STREAMING_CORS_ORIGINS must be a JSON list: {e}"
            ))
        })?;
        if let Some(bad) = cors_origins
            .iter()
            .find(|origin| HeaderValue::from_str(origin).is_err())
        {
            return Err(SettingsError(format!(
                "VIDEO_STREAMING_CORS_ORIGINS: {bad:?} is not a valid origin"
            )));
        }
        Ok(Self {
            bind_address: bind_address
                .parse()
                .map_err(|e| SettingsError(format!("VIDEO_STREAMING_BIND_ADDRESS: {e}")))?,
            cors_origins,
            jwks_url,
            jwt_issuer,
            jwt_audience,
            storage_endpoint,
            storage_access_key,
            storage_secret_key: Secret(storage_secret_key),
            buckets,
            max_streams: max_streams as usize,
            stream_timeout: Duration::from_secs(stream_timeout),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    const JWKS: (&str, &str) = (
        "VIDEO_STREAMING_JWKS_URL",
        "http://auth:8000/.well-known/jwks.json",
    );
    const STORAGE: [(&str, &str); 3] = [
        ("VIDEO_STREAMING_STORAGE_ENDPOINT", "http://storage:9000"),
        ("VIDEO_STREAMING_STORAGE_ACCESS_KEY", "the-access-key"),
        ("VIDEO_STREAMING_STORAGE_SECRET_KEY", "the-secret-key"),
    ];

    fn with_required(extra: &[(&'static str, &'static str)]) -> Vec<(&'static str, &'static str)> {
        let mut pairs = vec![JWKS];
        pairs.extend(STORAGE);
        pairs.extend_from_slice(extra);
        pairs
    }

    fn from(pairs: &[(&str, &str)]) -> Result<Settings, SettingsError> {
        let env: HashMap<String, String> = pairs
            .iter()
            .map(|(k, v)| (k.to_string(), v.to_string()))
            .collect();
        Settings::from_lookup(|name| env.get(name).cloned())
    }

    #[test]
    fn the_defaults_listen_on_every_interface_and_allow_no_origin() {
        let settings = from(&with_required(&[])).unwrap();

        assert_eq!(settings.bind_address, "0.0.0.0:8000".parse().unwrap());
        assert!(settings.cors_origins.is_empty());
        assert_eq!(settings.jwt_issuer, "mytube-auth");
        assert_eq!(settings.jwt_audience, "mytube");
    }

    #[test]
    fn the_values_come_from_the_prefixed_variables() {
        let settings = from(&with_required(&[
            ("VIDEO_STREAMING_JWT_ISSUER", "another-auth"),
            ("VIDEO_STREAMING_JWT_AUDIENCE", "another-application"),
            ("VIDEO_STREAMING_BIND_ADDRESS", "127.0.0.1:9000"),
            (
                "VIDEO_STREAMING_CORS_ORIGINS",
                r#"["http://a.test","http://b.test"]"#,
            ),
            (
                "VIDEO_STREAMING_BUCKETS",
                r#"["processed-videos","previews"]"#,
            ),
        ]))
        .unwrap();

        assert_eq!(settings.bind_address, "127.0.0.1:9000".parse().unwrap());
        assert_eq!(settings.cors_origins, ["http://a.test", "http://b.test"]);
        assert_eq!(settings.jwks_url, "http://auth:8000/.well-known/jwks.json");
        assert_eq!(settings.jwt_issuer, "another-auth");
        assert_eq!(settings.jwt_audience, "another-application");
    }

    #[test]
    fn a_variable_without_the_prefix_is_ignored() {
        assert!(
            from(&with_required(&[("CORS_ORIGINS", r#"["http://a.test"]"#)]))
                .unwrap()
                .cors_origins
                .is_empty()
        );
    }

    #[test]
    fn a_value_that_makes_no_sense_stops_the_start_and_names_the_variable() {
        let address = from(&with_required(&[(
            "VIDEO_STREAMING_BIND_ADDRESS",
            "nowhere",
        )]))
        .unwrap_err();
        let origins = from(&with_required(&[(
            "VIDEO_STREAMING_CORS_ORIGINS",
            "http://a.test",
        )]))
        .unwrap_err();

        assert!(address.0.contains("VIDEO_STREAMING_BIND_ADDRESS"));
        assert!(origins.0.contains("VIDEO_STREAMING_CORS_ORIGINS"));
    }

    #[test]
    fn an_origin_that_cannot_be_a_header_value_stops_the_start() {
        let error = from(&with_required(&[(
            "VIDEO_STREAMING_CORS_ORIGINS",
            r#"["http://a.test\n"]"#,
        )]))
        .unwrap_err();

        assert!(error.0.contains("not a valid origin"), "{}", error.0);
    }

    #[test]
    fn what_the_service_cannot_start_without_is_required_and_named() {
        for missing in [
            "VIDEO_STREAMING_JWKS_URL",
            "VIDEO_STREAMING_STORAGE_ENDPOINT",
            "VIDEO_STREAMING_STORAGE_ACCESS_KEY",
            "VIDEO_STREAMING_STORAGE_SECRET_KEY",
        ] {
            let others: Vec<_> = with_required(&[])
                .into_iter()
                .filter(|(name, _)| *name != missing)
                .collect();

            assert!(from(&others).unwrap_err().0.contains(missing), "{missing}");
        }
    }

    #[test]
    fn the_buckets_that_are_served_are_the_processed_videos_unless_told_otherwise() {
        assert_eq!(
            from(&with_required(&[])).unwrap().buckets,
            ["processed-videos"]
        );
    }

    #[test]
    fn the_limits_of_the_streams_have_defaults_and_come_from_the_variables() {
        let defaults = from(&with_required(&[])).unwrap();
        let set = from(&with_required(&[
            ("VIDEO_STREAMING_MAX_STREAMS", "10"),
            ("VIDEO_STREAMING_STREAM_TIMEOUT_SECONDS", "30"),
        ]))
        .unwrap();

        assert_eq!(
            (defaults.max_streams, defaults.stream_timeout),
            (256, Duration::from_secs(300))
        );
        assert_eq!(
            (set.max_streams, set.stream_timeout),
            (10, Duration::from_secs(30))
        );
    }

    #[test]
    fn a_limit_that_is_not_a_positive_number_stops_the_start_and_names_the_variable() {
        for (name, value) in [
            ("VIDEO_STREAMING_MAX_STREAMS", "0"),
            ("VIDEO_STREAMING_MAX_STREAMS", "many"),
            ("VIDEO_STREAMING_STREAM_TIMEOUT_SECONDS", "0"),
        ] {
            let error = from(&with_required(&[(name, value)])).unwrap_err();

            assert!(error.0.contains(name), "{name}={value}");
        }
    }

    #[test]
    fn the_secret_key_does_not_show_in_the_debug_output_of_the_settings() {
        let settings = from(&with_required(&[])).unwrap();

        assert!(!format!("{settings:?}").contains("the-secret-key"));
    }
}
