#!/usr/bin/env node
import { App } from "aws-cdk-lib";
import { ArchiveAgentsStack } from "../lib/stack";

const app = new App();
new ArchiveAgentsStack(app, "ArchiveAnswerAgents", {
  imageTag: app.node.tryGetContext("imageTag") ?? "latest",
  modelId: app.node.tryGetContext("modelId") ?? "anthropic.claude-sonnet-4-5-20250929-v1:0",
  dailyInputTokens: Number(app.node.tryGetContext("dailyInputTokens") ?? 50_000_000),
  env: { region: process.env.CDK_DEFAULT_REGION ?? "eu-west-2" },
});
