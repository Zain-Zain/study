import { Container } from "@cloudflare/containers";

const SECRETS = [
  "ANTHROPIC_API_KEY",
  "DATABASE_URL",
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

  // fetch() only starts the container when it isn't healthy; widen that start's 20s port wait,
  // since uvicorn binds only after the migrations ran (and Neon may be waking up)
  override async startAndWaitForPorts(ports?: any, cancellationOptions?: any, startOptions?: any) {
    if (typeof ports === "object" && ports !== null && !Array.isArray(ports)) {
      return super.startAndWaitForPorts({
        ...ports,
        cancellationOptions: { portReadyTimeoutMS: 120_000, ...ports.cancellationOptions },
      });
    }
    return super.startAndWaitForPorts(
      ports,
      { portReadyTimeoutMS: 120_000, ...cancellationOptions },
      startOptions,
    );
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    // a Durable Object's location is fixed when first created, so the EU one gets its own name
    const app = env.APP.get(env.APP.idFromName("main-eu"), { locationHint: "weur" });
    return app.fetch(request);
  },
};
