# SKILLS.md

## Evaluate a new model version
1. Add it under `versions` in `configs/agents.yml` with its prices and expected behaviour.
2. `aaa dev && aaa report`: the gate table shows its right answers, clean trajectories and spend on the team's
   evaluation questions, and whether it ships.

## Add a question type
1. Generate it with its correct answer per plan in `world.questions`, add it to `questions.mix`.
2. Answer it in `agents.Run.answer`, score it in `score.py`, name it in `TYPES` in `lab/report.py`.

## Add a guardrail
1. Write it in `guardrails.py` (no model calls), wire it in `agents.Run.run` behind a flag.
2. Add an ablation in `configs/lab.yml` and a claim in `configs/evals.yml` (before any held-out run).

## Ask one question and see the trajectory
`aaa ask "Which countries in Asia have a forecast GDP growth above 4% in 2027?" --user enterprise`

## Deploy to AgentCore
Build and push the container (`Dockerfile`) to the stack's ECR repository, then
`cd infra && npx cdk deploy -c imageTag=<tag> -c modelId=<bedrock model id>`.

## Refresh screenshots
`cd web && npm run build && npx vite preview --port 4319 --strictPort &`, then `python3 docs/screenshots/shoot.py`.
