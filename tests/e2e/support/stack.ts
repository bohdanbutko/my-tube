import { execFileSync } from "node:child_process";

const ROOT = new URL("../../..", import.meta.url).pathname;

/** Runs `docker compose` on the stack of the repository (the scenarios stop and start its containers). */
export function compose(...args: string[]): string {
  return execFileSync("docker", ["compose", ...args], {
    cwd: ROOT,
    encoding: "utf8",
    // `stop`, `start`, and `exec` build nothing, but Compose reads the build secret of the files all the same
    env: { ...process.env, GITHUB_TOKEN: process.env.GITHUB_TOKEN ?? "not-used" },
  });
}

/** Where a consumer group of Kafka stands: moves its offsets to the beginning of every topic it has (it must be stopped). */
export function replayFromTheStart(group: string): void {
  compose(
    "exec",
    "-T",
    "kafka",
    "/opt/kafka/bin/kafka-consumer-groups.sh",
    "--bootstrap-server",
    "kafka:19092",
    "--group",
    group,
    "--reset-offsets",
    "--to-earliest",
    "--all-topics",
    "--execute",
  );
}
