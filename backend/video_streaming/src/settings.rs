use axum::http::HeaderValue;
use std::net::SocketAddr;

#[derive(Debug, PartialEq)]
pub struct Settings {
    pub bind_address: SocketAddr,
    pub cors_origins: Vec<String>,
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
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    fn from(pairs: &[(&str, &str)]) -> Result<Settings, SettingsError> {
        let env: HashMap<String, String> = pairs
            .iter()
            .map(|(k, v)| (k.to_string(), v.to_string()))
            .collect();
        Settings::from_lookup(|name| env.get(name).cloned())
    }

    #[test]
    fn the_defaults_listen_on_every_interface_and_allow_no_origin() {
        let settings = from(&[]).unwrap();

        assert_eq!(settings.bind_address, "0.0.0.0:8000".parse().unwrap());
        assert!(settings.cors_origins.is_empty());
    }

    #[test]
    fn the_values_come_from_the_prefixed_variables() {
        let settings = from(&[
            ("VIDEO_STREAMING_BIND_ADDRESS", "127.0.0.1:9000"),
            (
                "VIDEO_STREAMING_CORS_ORIGINS",
                r#"["http://a.test","http://b.test"]"#,
            ),
        ])
        .unwrap();

        assert_eq!(settings.bind_address, "127.0.0.1:9000".parse().unwrap());
        assert_eq!(settings.cors_origins, ["http://a.test", "http://b.test"]);
    }

    #[test]
    fn a_variable_without_the_prefix_is_ignored() {
        assert!(
            from(&[("CORS_ORIGINS", r#"["http://a.test"]"#)])
                .unwrap()
                .cors_origins
                .is_empty()
        );
    }

    #[test]
    fn a_value_that_makes_no_sense_stops_the_start_and_names_the_variable() {
        let address = from(&[("VIDEO_STREAMING_BIND_ADDRESS", "nowhere")]).unwrap_err();
        let origins = from(&[("VIDEO_STREAMING_CORS_ORIGINS", "http://a.test")]).unwrap_err();

        assert!(address.0.contains("VIDEO_STREAMING_BIND_ADDRESS"));
        assert!(origins.0.contains("VIDEO_STREAMING_CORS_ORIGINS"));
    }

    #[test]
    fn an_origin_that_cannot_be_a_header_value_stops_the_start() {
        let error =
            from(&[("VIDEO_STREAMING_CORS_ORIGINS", r#"["http://a.test\n"]"#)]).unwrap_err();

        assert!(error.0.contains("not a valid origin"), "{}", error.0);
    }
}
