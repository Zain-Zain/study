import { Container, getContainer } from "@cloudflare/containers";

const SECRETS = [
  "ANTHROPIC_API_KEY",
  "DATABASE_URL",
  "SIGNUP_CODE",
  "R2_BUCKET",
  "R2_ENDPOINT",
  "R2_ACCESS_KEY_ID",
  "R2_SECRET_ACCESS_KEY",
  // optional: only passed through when set
  "APP_MONTHLY_BUDGET_USD",
  "USER_MONTHLY_BUDGET_USD",
  "AI_HOURLY_CALL_LIMIT",
] as const;

interface Env {
  APP: DurableObjectNamespace<AppContainer>;
  ANTHROPIC_API_KEY: string;
  DATABASE_URL: string;
  SIGNUP_CODE: string;
  R2_BUCKET: string;
  R2_ENDPOINT: string;
  R2_ACCESS_KEY_ID: string;
  R2_SECRET_ACCESS_KEY: string;
  APP_MONTHLY_BUDGET_USD?: string;
  USER_MONTHLY_BUDGET_USD?: string;
  AI_HOURLY_CALL_LIMIT?: string;
}

export class AppContainer extends Container<Env> {
  defaultPort = 8080;
  sleepAfter = "30m";

  constructor(ctx: DurableObjectState<{}>, env: Env) {
    super(ctx, env);
    // the container only sees what we pass here; unset secrets are skipped
    this.envVars = Object.fromEntries(
      SECRETS.flatMap((k) => (env[k] ? [[k, env[k]]] : [])),
    ) as Record<string, string>;
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const container = getContainer(env.APP, "main");
    // the default 20s port wait is too short: uvicorn only binds after the migrations ran
    await container.startAndWaitForPorts({
      ports: 8080,
      cancellationOptions: { portReadyTimeoutMS: 120_000 },
    });
    return container.fetch(request);
  },
};
