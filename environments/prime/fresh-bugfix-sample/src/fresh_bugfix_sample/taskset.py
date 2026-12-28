"""Load the vendored Harbor sample and point each task at its GHCR image."""

from pathlib import Path

import verifiers.v1 as vf
from verifiers.v1.tasksets.harbor import HarborConfig, HarborTask, HarborTaskset
from verifiers.v1.tasksets.harbor.taskset import parse_task

TASKS_DIR = Path(__file__).resolve().parent / "tasks"
IMAGE_TEMPLATE = "ghcr.io/safesightanalytics/fresh-bugfix-{task}:1.0.0"


class FreshBugfixSampleConfig(HarborConfig):
    dataset: str = "fresh-bugfix-sample"
    # The vendored tasks ship Dockerfiles, not docker_image. Accept them, then
    # replace the image with the pre-built GHCR reference below.
    ignore_dockerfile: bool = True


class FreshBugfixSampleTaskset(
    HarborTaskset, vf.Taskset[HarborTask, FreshBugfixSampleConfig]
):
    def load(self) -> list[HarborTask]:
        task_dirs = sorted(p for p in TASKS_DIR.iterdir() if (p / "task.toml").exists())
        if self.config.tasks is not None:
            wanted = set(self.config.tasks)
            task_dirs = [p for p in task_dirs if p.name in wanted]
        if not task_dirs:
            raise ValueError(f"no harbor tasks found in {TASKS_DIR}")
        loaded = []
        for idx, task_dir in enumerate(task_dirs):
            task = HarborTask(parse_task(task_dir, idx, self.config), self.config.task)
            image = IMAGE_TEMPLATE.format(task=task_dir.name.lower())
            loaded.append(task.with_data(image=image))
        return loaded
