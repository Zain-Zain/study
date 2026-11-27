import { Container, getContainer } from "@cloudflare/containers";

const SECRETS = [
  "ANTHROPIC_API_KEY",
  "DATABASE_URL",
  "SIGNUP_CODE",
  "R2_BUCKET",
  "R2_ENDPOINT",
  "R2_ACCESS_KEY_ID",
  "R2_SECRET_ACCESS_KEY",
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
}

export class AppContainer extends Container<Env> {
  defaultPort = 8080;
  sleepAfter = "30m";

  constructor(ctx: DurableObjectState<{}>, env: Env) {
    super(ctx, env);
    // the container only sees what we pass here; unset secrets are skipped
    this.envVars = Object.fromEntries(
      SECRETS.filter((k) => env[k]).map((k) => [k, env[k]]),
    );
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    return getContainer(env.APP, "main").fetch(request);
  },
};
