# Audit of the "Done when" criteria against the tests (before v1.0)

Every story of `backlog.md` with a "Done when" is listed with what proves it. **Test** means an automated test (the path is from the project folder; the names are the names of the tests, shortened). **CI** is a step of a workflow. **Task** is a check run by hand through mise (`mise run …`). Date of the audit: 2026-11-27.

Result: every criterion has a proof. Two gaps were closed with tests (marked **closed**), three criteria changed meaning and the backlog says so, and four criteria are proved by a task or by hand because a unit test cannot show them (marked **by hand**).

## E1: infrastructure

| Story | Criterion | Proof |
| ----- | --------- | ----- |
| S1 | `mise run install` installs the tools of the root and of every project | CI: each workflow installs the tools from the `mise.toml` of its project |
| S2 | one command, every container healthy | CI `infra.yml`: `docker compose up --wait` of the infrastructure; Task: `stack:up` |
| S3 | a trace and a log are visible in Grafana | CI `infra.yml`: "Send test telemetry through the collector" and "Check that the telemetry arrived"; Task: `otel-probe` |
| S4 | an incompatible schema is rejected | CI `infra.yml` ("rejects an incompatible one", `FULL_TRANSITIVE`); Test: `libs/common` `test_a_breaking_change_is_refused_and_means_a_new_event_type` |
| S5 | the topic task is idempotent | CI `infra.yml`: "Create the Kafka topics again (must be idempotent)", the same for buckets and schemas |
| S6 | an import from `adapters` into `domain` fails the linter | Test: `tests/architecture/test_dependency_rule.py` in every Python service (`test_a_violation_fails_the_check`) |
| S7 | the main actions run through `mise run` | Task: `mise tasks`; CI runs only mise tasks |
| S8 | a failing test blocks the merge; one service does not trigger the others | CI: path filters of the workflows; the rule is the one of decision 0026 (**by hand**: a private repository without branch protection, the merge is made only on green) |

## E2: `common`

| Story | Criterion | Proof |
| ----- | --------- | ----- |
| S1 | a service installs a pinned version | Test: `test_the_version_comes_from_the_package_metadata`, `…has_the_form_of_a_release_tag`; CI `common-release.yml`; the services pin a tag in `pyproject.toml` |
| S2 | the envelope is built and parsed the same way | Test: `unit/events/test_envelope.py` (`test_headers_and_the_message_give_the_envelope_back_unchanged` and the rest) |
| S3 | an event is delivered after a crash between commit and publish | Test: `integration/outbox/test_outbox_publisher.py` (`test_an_event_sent_before_the_publisher_stopped_is_published_again`, `test_a_failure_stops_the_run_and_keeps_what_was_published_before_it`), `test_save_event.py` |
| S4 | several types in one topic | Test: `integration/kafka/test_kafka_events.py::test_several_event_types_of_one_topic_reach_their_own_handlers` |
| S5 | a request is a trace, the logs are found by `trace_id` | Test: `unit/observability/test_observability.py` (`test_a_request_is_a_server_span_…`, `test_a_log_line_is_json_with_the_ids_of_the_span_of_the_request`); e2e `trace.spec.ts` |
| S6 | valid accepted, expired and forged rejected, `auth` not called each time | Test: `unit/auth/test_jwt_verifier.py` (`test_many_tokens_are_verified_without_asking_auth_each_time`, wrong claims, other key, no signature, key as a shared secret), `test_jwks_client.py`; the same for Rust in `tests/token.rs`, `tests/jwks.rs` |
| S7 | redelivering the same event does not change state | **Changed:** there is no shared helper; every consumer is idempotent by its data (the id of the video, the job per video, the id of the event for the emails). Test, one in each consumer: `notification` `test_the_authors_get_one_email_each_…however_many_times`, `video_processing` `test_an_uploaded_video_gets_one_job_…however_many_times_the_event_arrives`, `video_catalog` `test_the_events_of_the_two_topics_build_the_videos_whichever_comes_first_and_however_many_times`, `user` `test_every_user_gets_a_profile_…twice_is_once`; e2e `resilience.spec.ts` ("the events are delivered again") |
| S8 | a poison message goes to the DLQ and the next ones are handled | Test: `integration/kafka/test_dead_letters.py::test_a_poison_event_is_tried_a_few_times_then_goes_to_the_dead_letter_topic_and_the_next_one_is_handled`; and in every consumer `test_an_event_that_cannot_be_handled_goes_to_the_dead_letters_…` |
| S9 | publishing and handling are one trace | Test: `integration/kafka/test_trace_context.py`; e2e `trace.spec.ts` |

## E3: `auth`

| Story | Criterion | Proof |
| ----- | --------- | ----- |
| S1 | after sign-up the event is in `identity-events` | Test: `integration/postgres/test_event_publishing.py` (through a real Kafka) |
| S2 | a wrong password and an unknown email answer the same | Test: `unit/application/test_login.py::test_a_wrong_password_and_an_unknown_email_fail_the_same_way_and_cost_the_same_work`, `integration/test_login_api.py::test_every_kind_of_wrong_credentials_gets_the_same_answer_and_no_cookie` |
| S3 | a revoked or expired refresh token is rejected | Test: `unit/application/test_refresh_and_logout.py` (unknown or expired; after logout; an old token is theft) |
| S4 | after logout the token no longer works | Test: `test_after_a_logout_the_refresh_token_no_longer_works`, `integration/test_session_api.py` |
| S5 | a token is verified by a third-party library with the JWKS | Test: `integration/postgres/test_service.py::test_a_token_of_auth_is_verified_by_another_library_with_the_keys_of_the_jwks` |
| S6 | a password change revokes the tokens, an email change puts the event in the topic | Test: `test_change_password.py::test_all_the_refresh_tokens_of_the_account_are_revoked…`; **closed:** `test_event_publishing.py` now sends an email change through the real Kafka too (it checked the sign-up only), mutation-checked |
| S7 | the same response for known and unknown emails | Test: `test_request_password_reset.py::test_an_unknown_email_…_is_answered_the_same_…`, `integration/test_password_reset_api.py::test_asking_for_a_link_is_answered_the_same_for_every_email` |
| S8 | the token is single-use and short-lived, the sessions end | Test: `test_reset_password.py` (once, expired, every session ends), `test_account_repository.py::test_of_two_requests_with_the_same_link_only_one_gets_it` |

## E4 to E6: the video

| Story | Criterion | Proof |
| ----- | --------- | ----- |
| E4-S1 | upload in parts to the storage, an interrupted one continues | Test: `video_uploading` `integration/test_upload_flow.py::test_a_file_goes_to_the_storage_in_parts_…_an_interruption_costs_one_part`; web `continues an interrupted upload with the parts that are missing`; e2e `upload.spec.ts` |
| E4-S2 | an incomplete confirmation is rejected, a repeated one makes no second event | Test: `test_complete_upload.py` (`parts_that_are_missing…`, `confirming_again…`), `test_upload_flow.py::test_confirming_again_and_confirming_at_the_same_moment_write_the_event_once` |
| E5-S1 | redelivery makes no second job | Test: `test_enqueue_transcoding.py::test_the_same_event_again_makes_no_second_job_…`, `test_job_repository.py::test_two_events_at_the_same_moment_make_one_job` |
| E5-S2 | a stopped worker finishes or returns the job | Test: `integration/test_worker.py` (`…lets_the_job_in_hand_finish…`, `…gives_the_job_back_to_the_queue_when_it_does_not_finish_in_time`); Task: `cluster:test` (workers); e2e `resilience.spec.ts` |
| E5-S3 | a ready video has a preview | Test: `test_ffmpeg_toolkit.py::test_transcode_makes_the_renditions_the_master_playlist_and_the_preview`, `test_worker_end_to_end.py`; e2e `feed.spec.ts` |
| E5-S4 | a corrupt file is `VideoFailed`, not a hang | Test: `test_process_video.py::test_a_file_that_cannot_be_turned_into_a_video_fails_the_job_…`, `test_worker_end_to_end.py::test_a_job_that_cannot_be_done_fails_with_a_reason_…` |
| E5-S5 | a job that fails N times ends in the DLQ and the video gets `VideoFailed` | Test: `test_worker_end_to_end.py::test_a_job_that_fails_every_attempt_ends_failed_in_the_dead_letter_queue_and_tells_the_video`, `test_queue_topology.py` |
| E6-S1 | the status follows the latest event | Test: `video_catalog` `unit/domain/test_video.py` (the events in any order; failed then ready) |
| E6-S2 | unprocessed and failed videos are not in the feed | Test: `integration/postgres/test_feed_read_model.py::test_a_video_that_is_not_ready_or_not_described_yet_is_hidden` |
| E6-S3 | the page has everything to show and play | Test: `integration/test_video_page_api.py::test_the_page_is_public_and_has_everything_to_show_and_to_play_the_video` |
| E6-S4 | authors see their videos in any status | Test: `test_my_videos_read_model.py`, `test_my_videos_api.py` |
| E6-S5 | only the author edits | Test: `test_video_details_api.py::test_somebody_else_is_refused_with_403_and_nothing_changes`, `test_video_events.py::test_somebody_else_cannot_change_the_text` |
| E6-S6 | invalid transitions are rejected | Test: `unit/domain/test_video_events.py::test_a_command_that_the_state_forbids_is_refused_and_records_nothing`, `test_video.py::test_a_video_that_is_ready_cannot_fail` |
| E6-S7 | after the tables are dropped a rebuild restores the data | Test: `integration/postgres/test_projection_rebuild.py` |
| E6-S8 | the external behavior did not change | Test: the API tests of the catalog (`test_feed_api.py`, `test_video_page_api.py`, `test_my_videos_api.py`) ran unchanged on both versions; e2e `feed.spec.ts` |
| E6-S9 | the aggregate is rebuilt from old and new event versions | Test: `integration/postgres/test_event_evolution.py`, `test_event_records.py` |

## E7 to E9: streaming, notifications, profiles

| Story | Criterion | Proof |
| ----- | --------- | ----- |
| E7-S1 | the service runs in Compose with the others | CI: the `video-streaming` image job; e2e on Compose and on the cluster |
| E7-S2 | no token or a bad one is a 401 | Test: Rust `tests/service.rs` (`…without_a_token_is_a_401…`, `…with_a_bad_token_is_a_401`, `…keys_of_auth_cannot_be_had_it_is_a_503_not_a_401`) |
| E7-S3 | the video plays in hls.js with resolution switching | Test: `test_transcode_makes_the_renditions_…` (the master lists 720p, 480p, 360p), Rust `tests/files.rs` (manifest, ranges); e2e `feed.spec.ts` (the player requests the manifests and the segments with the token). **By hand:** the switch itself is the adaptive logic of hls.js; the test video is too short to make it switch, so it is not asserted |
| E7-S4 | the requests are traces next to the Python ones | Test: Rust `tests/telemetry.rs` (continues the trace of the caller; JSON logs with the same fields) |
| E8-S1 | the directory has the emails of users that registered earlier | **Replaced by E14-S2 (0045):** `notification` keeps no directory; the proof is the next row |
| E8-S2 | no second email on redelivery; `auth` down does not prevent sending | Test: no second email: `test_notifications.py::test_an_event_that_comes_twice_sends_no_second_email`, the consumer test. **Changed:** since E14-S2 an `auth` that is down delays the email (the event is delivered again): `test_when_auth_is_down_the_event_fails_without_marking_the_email_sent_and_the_next_delivery_sends_it` |
| E8-S3 | the author gets an email with a clear explanation | Test: `test_a_failure_tells_the_author_why_in_words`; consumer test (`too long` in the text) |
| E8-S4 | an open tab gets the notification without a reload | Test: `integration/test_stream.py`; web `tells the user that a video is ready…`; e2e `feed.spec.ts` ("Your video … is ready" without a reload) |
| E8-S5 | after an email change the next notification goes to the new address | **Replaced by E14-S2:** the address is asked of `auth` when the email is sent: `test_the_address_is_asked_of_auth_when_the_email_is_sent_so_a_changed_one_is_used`; e2e `account.spec.ts` changes the email |
| E8-S6 | the link in the email leads to a new password | Test: consumer `test_a_reset_link_goes_to_the_address_of_the_event_and_only_once`; e2e `account.spec.ts` (the whole way through Mailpit) |
| E9-S1 | profiles exist for earlier users | Test: `user` `integration/test_consumer.py::test_every_user_gets_a_profile_also_those_who_signed_up_before_the_service_ran_and_twice_is_once` |
| E9-S2 | users edit only their own profile | Test: `test_profiles_api.py::test_the_user_changes_their_own_profile_and_only_that_one`, `test_avatar.py::test_nobody_can_make_a_picture_of_somebody_else_their_avatar` |
| E9-S3 | the avatar is shown in the client | Test: web `puts the avatar of the user, fetched with the token, in the header`; e2e `profile.spec.ts` |

## E10: client

| Story | Criterion | Proof |
| ----- | --------- | ----- |
| S1 | a change of an API is caught by the compiler | CI `web.yml` (type check against the generated types) and the `test_openapi` of each service (the file follows the code) |
| S2 | the expiry of the access token is invisible | Test: web `tests/api/session-middleware.test.ts` (`renews the token after a 401 and repeats the request, so the user notices nothing`, once for requests at the same time, no loop) |
| S3 | after upload the video is processed; an interrupted upload continues | Test: web `tests/features/upload` (continues with the missing parts, retries, cancels); e2e `upload.spec.ts` |
| S4 | ready videos are shown with previews | Test: web `fetches the preview of a video with the access token and shows what came`; e2e `feed.spec.ts` |
| S5 | the video plays, the resolution switches | See E7-S3 (the token on every request is in e2e) |
| S6 | the status updates without a reload | Test: web `asks again while a video is processing, so it turns ready without a reload`; e2e `feed.spec.ts` |
| S7 | the notification appears in the UI | Test: web `tests/features/notifications` (ready, failed, reconnect, renewing the token); e2e |
| S8, S9 | profile, avatar, password reset | Test: web `tests/features/profile`, `tests/features/auth` (reset); e2e `profile.spec.ts`, `account.spec.ts` |

## E11 to E14

| Story | Criterion | Proof |
| ----- | --------- | ----- |
| E11-S1 | one trace from upload to notification | e2e `trace.spec.ts` (asks Tempo for the spans of every service in one trace) |
| E11-S2 | the metrics are in Prometheus | Test: `common` `unit/observability/test_metrics.py`, `test_outbox_publisher.py` (the gauges), `test_dead_letters.py::test_what_happened_to_each_event_is_counted`; verified live for the outbox on 2026-11-27 (PR #154) |
| E11-S3 | the dashboard shows where a video is stuck | **By hand:** the dashboard is a file (`infra/grafana/dashboards/overview.json`) loaded by provisioning; the queries are checked in Prometheus when it changes |
| E11-S4 | after recovery nothing is lost or duplicated | e2e `resilience.spec.ts` (the worker down, Kafka down, events delivered again; Task: `resilience`) |
| E11-S5 | a breaking schema change fails the build | CI `infra.yml` (`smoke`); proved with the closed PR #148 |
| E11-S6 | the e2e test passes against Compose | e2e `tests/e2e` (10 specs plus 3 of resilience, among them `journey.spec.ts` with two users, a broken file, and the session); CI `e2e.yml` runs them after a merge into `main`; also against the cluster |
| E12-S1..S4 | the cluster, the charts, the infrastructure, the configuration | CI `deploy.yml` and `deploy/tools/check.sh` (lint, probes, limits, no password in a manifest); Task: `cluster:install` |
| E12-S5 | an unready pod gets no traffic | Task: `cluster:test` (`probes.sh`) |
| E12-S6 | several workers in parallel, no job lost | Task: `cluster:test` (`workers.py`) |
| E12-S7 | `password-resets` is for `auth` (write) and `notification` (read) | Task: `cluster:test` (`acl.py`, 9 checks) |
| E14-S1 | a token with another audience is rejected | Test: `common` `test_jwt_verifier.py::test_a_token_with_wrong_claims_is_rejected`, Rust `tests/token.rs`, `auth` `test_jwt_access_tokens.py` |
| E14-S2 | a deleted user's email is not readable from the topic | Test: `auth` `test_the_events_of_the_identity_topic_carry_no_address`, `test_service_api.py`, `common` `test_auth_client.py`, `notification` consumer test; CI schema check (the field stays, with a default, always empty). **Not covered:** the old messages of the topic keep their addresses until the topic is emptied (0045) |
| E14-S3 | many failed logins are refused whatever the password | Test: `test_attempt_limits.py`, `test_attempt_counters.py`, `test_login_api.py::test_after_too_many_wrong_passwords_even_the_right_one_gets_a_429_without_a_cookie`; web (429) |
| E14-S4 | a stuck publisher is visible in Grafana | Test: `test_outbox_publisher.py` (the gauges grow with the clock, the heartbeat file); `deploy/tools/check.sh` (the probe); live check on the cluster |
| E14-S5 | the connection is released before the slow check | Test: `test_login.py::test_no_connection_is_held_while_the_password_is_checked` |
| E14-S6 | reusing an old refresh token revokes the session | Test: `test_using_an_old_refresh_token_again_is_taken_for_theft_and_ends_every_session_of_the_account` |
| E14-S7 | a pull request that breaks a schema fails CI | CI `infra.yml`; proved with PR #148 |

E13 (Kafka share groups, anonymous viewing) is not part of v1.0.
