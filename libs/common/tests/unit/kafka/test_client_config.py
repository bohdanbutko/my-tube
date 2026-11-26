import pytest

from mytube_common.kafka import client_config

SASL = {
    "KAFKA_SECURITY_PROTOCOL": "SASL_PLAINTEXT",
    "KAFKA_SASL_MECHANISM": "SCRAM-SHA-512",
    "KAFKA_SASL_USERNAME": "auth-outbox-publisher",
    "KAFKA_SASL_PASSWORD": "s3cret",
}


def test_without_a_word_of_security_in_the_environment_the_client_talks_plain():
    assert client_config("kafka:9092", {"enable.idempotence": True}, environ={}) == {
        "bootstrap.servers": "kafka:9092",
        "enable.idempotence": True,
    }


def test_the_user_and_the_password_of_the_environment_are_the_login_of_the_client():
    config = client_config("kafka:9092", environ=SASL)

    assert config == {
        "bootstrap.servers": "kafka:9092",
        "security.protocol": "SASL_PLAINTEXT",
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": "auth-outbox-publisher",
        "sasl.password": "s3cret",
    }


@pytest.mark.parametrize("missing", ["KAFKA_SASL_MECHANISM", "KAFKA_SASL_USERNAME", "KAFKA_SASL_PASSWORD"])
def test_a_login_that_is_not_whole_stops_the_service_instead_of_trying_without_it(missing: str):
    environ = {name: value for name, value in SASL.items() if name != missing}

    with pytest.raises(ValueError, match=missing):
        client_config("kafka:9092", environ=environ)
