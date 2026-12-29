# fresh-bugfix-sample

Prime Intellect Environments Hub package for the public 10-task SafeSight Fresh Bug-Fix sample in Harbor format.

The task folders are vendored under src/fresh_bugfix_sample/tasks. FreshBugfixSampleTaskset loads them with HarborTaskset and sets each task image to ghcr.io/safesightanalytics/fresh-bugfix-<task-folder-lowercase>:1.0.0.

Those images are built from each task's environment/Dockerfile. Prime Intellect does not build a Dockerfile for a single-container task, so the image must be pullable before a rollout can run.

## Local load check

    uv pip install -e .
    python -c "from fresh_bugfix_sample.taskset import FreshBugfixSampleConfig, FreshBugfixSampleTaskset; ts = FreshBugfixSampleTaskset(FreshBugfixSampleConfig()); tasks = list(ts.load()); print(len(tasks)); print(tasks[0].data.image)"

## Publish

After prime login:

    prime env push --path environments/prime/fresh-bugfix-sample --visibility PUBLIC
