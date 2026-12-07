import { App } from "aws-cdk-lib";
import { Match, Template } from "aws-cdk-lib/assertions";
import { test } from "node:test";
import { ArchiveAgentsStack } from "../lib/stack";

const template = () =>
  Template.fromStack(new ArchiveAgentsStack(new App(), "T", {
    imageTag: "abc123", modelId: "anthropic.claude-test", dailyInputTokens: 1000,
  }));

test("the runtime takes the reader's plan from a header, not the prompt", () => {
  template().hasResourceProperties("AWS::BedrockAgentCore::Runtime", {
    RequestHeaderConfiguration: { RequestHeaderAllowlist: ["X-Amzn-Bedrock-AgentCore-Runtime-Custom-Plan"] },
    ProtocolConfiguration: "HTTP",
  });
});

test("the role can invoke one model and nothing broader", () => {
  template().hasResourceProperties("AWS::IAM::Policy", {
    PolicyDocument: { Statement: Match.arrayWith([Match.objectLike({
      Action: ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
      Resource: Match.arrayWith([{ "Fn::Join": ["", Match.arrayWith([Match.stringLikeRegexp("foundation-model/anthropic.claude-test")])] }]),
    })]) },
  });
});

test("token spend has an alarm", () => {
  template().hasResourceProperties("AWS::CloudWatch::Alarm", { Threshold: 1000, MetricName: "InputTokenCount" });
});
