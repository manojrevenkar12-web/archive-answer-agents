import { CfnOutput, Duration, Stack, StackProps } from "aws-cdk-lib";
import * as agentcore from "aws-cdk-lib/aws-bedrockagentcore";
import * as cloudwatch from "aws-cdk-lib/aws-cloudwatch";
import * as actions from "aws-cdk-lib/aws-cloudwatch-actions";
import * as ecr from "aws-cdk-lib/aws-ecr";
import * as iam from "aws-cdk-lib/aws-iam";
import * as sns from "aws-cdk-lib/aws-sns";
import { Construct } from "constructs";

export interface ArchiveAgentsProps extends StackProps {
  /** Image tag of the agent container (src/aaa/runtime/agentcore_app.py) in the stack's ECR repository. */
  imageTag: string;
  /** Bedrock model the agents call. */
  modelId: string;
  /** Daily input-token ceiling before the cost alarm fires. */
  dailyInputTokens: number;
}

/** The archive agents on Amazon Bedrock AgentCore Runtime: the container, a role that can call one model and
 * nothing else, the header that carries the reader's plan from the identity layer, and a token-spend alarm. */
export class ArchiveAgentsStack extends Stack {
  constructor(scope: Construct, id: string, props: ArchiveAgentsProps) {
    super(scope, id, props);

    const repo = new ecr.Repository(this, "AgentImages", { imageScanOnPush: true });

    const role = new iam.Role(this, "RuntimeRole", {
      assumedBy: new iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
      description: "Archive answer agents: invoke one model, pull its image, write logs",
    });
    role.addToPolicy(new iam.PolicyStatement({
      actions: ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
      resources: [
        `arn:${this.partition}:bedrock:*::foundation-model/${props.modelId}`,
        `arn:${this.partition}:bedrock:${this.region}:${this.account}:inference-profile/*`,
      ],
    }));
    repo.grantPull(role);
    role.addToPolicy(new iam.PolicyStatement({
      actions: ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
      resources: [`arn:${this.partition}:logs:${this.region}:${this.account}:log-group:/aws/bedrock-agentcore/*`],
    }));

    const runtime = new agentcore.CfnRuntime(this, "Runtime", {
      agentRuntimeName: "archive_answer_agents",
      description: "Supervisor, analyst and researcher agents over the archive and the forecast API",
      roleArn: role.roleArn,
      agentRuntimeArtifact: {
        containerConfiguration: { containerUri: `${repo.repositoryUri}:${props.imageTag}` },
      },
      networkConfiguration: { networkMode: "PUBLIC" },
      protocolConfiguration: "HTTP",
      // the reader's plan arrives as a header set by the identity layer; the agent never reads it from the prompt
      requestHeaderConfiguration: {
        requestHeaderAllowlist: ["X-Amzn-Bedrock-AgentCore-Runtime-Custom-Plan"],
      },
      environmentVariables: { AAA_MODEL_ID: props.modelId },
    });

    const topic = new sns.Topic(this, "SpendAlerts");
    const tokens = new cloudwatch.Metric({
      namespace: "AWS/Bedrock",
      metricName: "InputTokenCount",
      dimensionsMap: { ModelId: props.modelId },
      statistic: "Sum",
      period: Duration.days(1),
    });
    new cloudwatch.Alarm(this, "DailyTokenBudget", {
      metric: tokens,
      threshold: props.dailyInputTokens,
      evaluationPeriods: 1,
      alarmDescription: "Model spend for the archive agents is above the daily budget",
    }).addAlarmAction(new actions.SnsAction(topic));

    new CfnOutput(this, "RuntimeArn", { value: runtime.attrAgentRuntimeArn });
    new CfnOutput(this, "ImageRepository", { value: repo.repositoryUri });
  }
}
