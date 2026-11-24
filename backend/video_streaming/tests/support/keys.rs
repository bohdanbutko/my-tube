//! Fixed keys for the tests: two ES256 key pairs and their public keys as JWK (not secrets, they sign nothing real).

pub const PRIVATE_PEM_A: &str =
    "-----BEGIN PRIVATE KEY-----\nMIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgN9oz6alwKmwZ8gNq
JHWPWJIo6ahxVhSv+8ivIKZW8GihRANCAATL1WqEzcgyfOu7IuKOCIy5JRrDINnb
jcz56Mld/pEIhrF5WjAf0rQELKLaUX29SNWBml4w4zOhyiB4i5hz4HMy\n-----END PRIVATE KEY-----\n";
pub const PUBLIC_X_A: &str = "y9VqhM3IMnzruyLijgiMuSUawyDZ243M-ejJXf6RCIY";
pub const PUBLIC_Y_A: &str = "sXlaMB_StAQsotpRfb1I1YGaXjDjM6HKIHiLmHPgczI";

pub const PRIVATE_PEM_B: &str =
    "-----BEGIN PRIVATE KEY-----\nMIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgokEHIsmxwhuZnnPZ
8ZUG38rmpU16ag7qpkVTihAEO/2hRANCAAS/2VG/oAvhON6WIO53oab5tj6poGi5
zho3sMtftW4LtgwaYKvRgEDL4QwY4PeX9hsjHMIkvFckNsGSQG6UDwSY\n-----END PRIVATE KEY-----\n";
pub const PUBLIC_X_B: &str = "v9lRv6AL4TjeliDud6Gm-bY-qaBouc4aN7DLX7VuC7Y";
pub const PUBLIC_Y_B: &str = "DBpgq9GAQMvhDBjg95f2GyMcwiS8VyQ2wZJAbpQPBJg";
