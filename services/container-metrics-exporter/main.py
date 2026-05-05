from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock, Thread
from time import sleep, time
from typing import Iterable

import docker
from docker.errors import DockerException, NotFound
from fastapi import FastAPI, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
from prometheus_client.core import GaugeMetricFamily

app = FastAPI(title="Container Metrics Exporter", version="1.1.0")

REFRESH_INTERVAL_SECONDS = 10
STALE_AFTER_SECONDS = 60


@dataclass
class ContainerSnapshot:
    service: str
    container: str
    started_at_seconds: float
    cpu_percent: float
    memory_usage: float
    memory_limit: float
    memory_utilization: float
    restart_count: float
    running: float


@dataclass
class MetricsSnapshot:
    exporter_up: float = 0.0
    last_refresh_timestamp: float = 0.0
    refresh_duration_seconds: float = 0.0
    containers: list[ContainerSnapshot] | None = None


class MetricsCache:
    def __init__(self) -> None:
        self._lock = Lock()
        self._snapshot = MetricsSnapshot(containers=[])

    def get(self) -> MetricsSnapshot:
        with self._lock:
            return MetricsSnapshot(
                exporter_up=self._snapshot.exporter_up,
                last_refresh_timestamp=self._snapshot.last_refresh_timestamp,
                refresh_duration_seconds=self._snapshot.refresh_duration_seconds,
                containers=list(self._snapshot.containers or []),
            )

    def set(self, snapshot: MetricsSnapshot) -> None:
        with self._lock:
            self._snapshot = snapshot


METRICS_CACHE = MetricsCache()


def get_docker_client() -> docker.DockerClient:
    return docker.DockerClient(base_url="unix:///var/run/docker.sock", timeout=5)


def get_current_project_name(client: docker.DockerClient) -> str | None:
    try:
        container_id = Path("/etc/hostname").read_text(encoding="utf-8").strip()
        current = client.containers.get(container_id)
    except (OSError, NotFound, DockerException):
        return None

    labels = current.attrs.get("Config", {}).get("Labels", {}) or {}
    return labels.get("com.docker.compose.project")


def get_compose_containers(client: docker.DockerClient) -> list:
    project_name = get_current_project_name(client)
    containers = client.containers.list(all=True)
    selected = []

    for container in containers:
        labels = container.attrs.get("Config", {}).get("Labels", {}) or {}
        service = labels.get("com.docker.compose.service")
        if not service:
            continue
        if project_name and labels.get("com.docker.compose.project") != project_name:
            continue
        selected.append(container)

    return selected


def compute_cpu_percent(stats: dict) -> float:
    cpu_total = stats.get("cpu_stats", {}).get("cpu_usage", {}).get("total_usage", 0)
    precpu_total = stats.get("precpu_stats", {}).get("cpu_usage", {}).get("total_usage", 0)
    system_total = stats.get("cpu_stats", {}).get("system_cpu_usage", 0)
    presystem_total = stats.get("precpu_stats", {}).get("system_cpu_usage", 0)
    online_cpus = stats.get("cpu_stats", {}).get("online_cpus") or 1

    cpu_delta = cpu_total - precpu_total
    system_delta = system_total - presystem_total

    if cpu_delta <= 0 or system_delta <= 0:
        return 0.0

    return (cpu_delta / system_delta) * online_cpus * 100.0


def parse_started_at_seconds(value: str | None) -> float:
    if not value:
        return 0.0

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def collect_snapshot() -> MetricsSnapshot:
    started_at = time()
    containers_snapshot: list[ContainerSnapshot] = []
    exporter_up = 0.0
    client: docker.DockerClient | None = None

    try:
        client = get_docker_client()
        containers = get_compose_containers(client)
        exporter_up = 1.0

        for container in containers:
            try:
                container.reload()
            except DockerException:
                continue

            attrs = container.attrs
            labels = attrs.get("Config", {}).get("Labels", {}) or {}
            service = labels.get("com.docker.compose.service", container.name)
            container_name = container.name
            state = attrs.get("State", {}) or {}
            running = 1.0 if state.get("Running") else 0.0
            restart_count = float(attrs.get("RestartCount", 0))
            started_at_seconds = parse_started_at_seconds(state.get("StartedAt"))

            memory_usage = 0.0
            memory_limit = float(attrs.get("HostConfig", {}).get("Memory", 0) or 0)
            memory_utilization = 0.0
            cpu_percent = 0.0

            if running:
                try:
                    stats = container.stats(stream=False)
                    cpu_percent = compute_cpu_percent(stats)
                    memory_usage = float(stats.get("memory_stats", {}).get("usage", 0) or 0)
                    stats_memory_limit = float(stats.get("memory_stats", {}).get("limit", 0) or 0)
                    if stats_memory_limit > 0:
                        memory_limit = stats_memory_limit
                    if memory_limit > 0:
                        memory_utilization = (memory_usage / memory_limit) * 100.0
                except DockerException:
                    pass

            containers_snapshot.append(
                ContainerSnapshot(
                    service=service,
                    container=container_name,
                    started_at_seconds=started_at_seconds,
                    cpu_percent=cpu_percent,
                    memory_usage=memory_usage,
                    memory_limit=memory_limit,
                    memory_utilization=memory_utilization,
                    restart_count=restart_count,
                    running=running,
                )
            )
    except DockerException:
        exporter_up = 0.0
    finally:
        if client is not None:
            client.close()

    return MetricsSnapshot(
        exporter_up=exporter_up,
        last_refresh_timestamp=time(),
        refresh_duration_seconds=time() - started_at,
        containers=containers_snapshot,
    )


def refresh_cache_forever() -> None:
    while True:
        METRICS_CACHE.set(collect_snapshot())
        sleep(REFRESH_INTERVAL_SECONDS)


class DockerMetricsCollector:
    def collect(self) -> Iterable[GaugeMetricFamily]:
        snapshot = METRICS_CACHE.get()

        exporter_up = GaugeMetricFamily(
            "docker_metrics_exporter_up",
            "Whether the container metrics exporter could talk to the Docker API.",
        )
        last_refresh = GaugeMetricFamily(
            "docker_metrics_exporter_last_refresh_timestamp_seconds",
            "Unix timestamp of the last successful cache refresh attempt.",
        )
        refresh_duration = GaugeMetricFamily(
            "docker_metrics_exporter_refresh_duration_seconds",
            "Duration of the most recent Docker metrics cache refresh.",
        )
        container_cpu = GaugeMetricFamily(
            "docker_container_cpu_usage_percent",
            "Container CPU usage percent based on Docker stats.",
            labels=["service", "container"],
        )
        container_started_at = GaugeMetricFamily(
            "docker_container_started_at_seconds",
            "Unix timestamp when the current container process last started.",
            labels=["service", "container"],
        )
        container_memory_usage = GaugeMetricFamily(
            "docker_container_memory_usage_bytes",
            "Container memory usage in bytes.",
            labels=["service", "container"],
        )
        container_memory_limit = GaugeMetricFamily(
            "docker_container_memory_limit_bytes",
            "Container memory limit in bytes.",
            labels=["service", "container"],
        )
        container_memory_utilization = GaugeMetricFamily(
            "docker_container_memory_utilization_percent",
            "Container memory utilization percent relative to its limit.",
            labels=["service", "container"],
        )
        container_restarts = GaugeMetricFamily(
            "docker_container_restart_count",
            "Docker restart count for the container.",
            labels=["service", "container"],
        )
        container_running = GaugeMetricFamily(
            "docker_container_running",
            "Whether the container is currently running.",
            labels=["service", "container"],
        )

        exporter_up.add_metric([], snapshot.exporter_up)
        last_refresh.add_metric([], snapshot.last_refresh_timestamp)
        refresh_duration.add_metric([], snapshot.refresh_duration_seconds)

        for container in snapshot.containers or []:
            labels = [container.service, container.container]
            container_started_at.add_metric(labels, container.started_at_seconds)
            container_cpu.add_metric(labels, container.cpu_percent)
            container_memory_usage.add_metric(labels, container.memory_usage)
            container_memory_limit.add_metric(labels, container.memory_limit)
            container_memory_utilization.add_metric(labels, container.memory_utilization)
            container_restarts.add_metric(labels, container.restart_count)
            container_running.add_metric(labels, container.running)

        yield exporter_up
        yield last_refresh
        yield refresh_duration
        yield container_started_at
        yield container_cpu
        yield container_memory_usage
        yield container_memory_limit
        yield container_memory_utilization
        yield container_restarts
        yield container_running


@app.on_event("startup")
def start_cache_refresher() -> None:
    METRICS_CACHE.set(collect_snapshot())
    Thread(target=refresh_cache_forever, daemon=True).start()


@app.get("/health")
def health(response: Response) -> dict[str, float | str]:
    snapshot = METRICS_CACHE.get()
    age_seconds = time() - snapshot.last_refresh_timestamp if snapshot.last_refresh_timestamp else float("inf")

    if snapshot.exporter_up != 1.0 or age_seconds > STALE_AFTER_SECONDS:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "degraded",
            "service": "container-metrics-exporter",
            "last_refresh_age_seconds": round(age_seconds, 2),
        }

    return {
        "status": "healthy",
        "service": "container-metrics-exporter",
        "last_refresh_age_seconds": round(age_seconds, 2),
    }


@app.get("/metrics")
def metrics() -> Response:
    registry = CollectorRegistry()
    registry.register(DockerMetricsCollector())
    return Response(
        content=generate_latest(registry),
        media_type=CONTENT_TYPE_LATEST,
        status_code=status.HTTP_200_OK,
    )
