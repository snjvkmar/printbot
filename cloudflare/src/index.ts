import { Container, getContainer } from "@cloudflare/containers";

// Secrets are set with `wrangler secret put NAME`; plain values live in "vars" or are set the same way.
const PASS_THROUGH = [
  "ANTHROPIC_API_KEY", "LLM_MODEL", "LLM_MODEL_CHEAP", "LLM_REVIEW", "LLM_PRICE_IN", "LLM_PRICE_OUT",
  "DATABASE_URL", "USER_HASH_SALT",
  "STORAGE_BACKEND", "S3_BUCKET", "S3_ENDPOINT_URL", "S3_REGION", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
  "REVIEW_MODE", "ADMIN_USER", "ADMIN_PASSWORD", "PILOT_ALLOWLIST", "DAILY_LIMIT_PER_USER",
  "DAILY_SPEND_CAP_CENTS", "CONTROLLER_NAME", "CONTROLLER_EMAIL",
  "WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "WHATSAPP_API_VERSION",
] as const;

type Env = { HANNA: DurableObjectNamespace<HannaContainer> } & Record<string, string | undefined>;

export class HannaContainer extends Container<Env> {
  defaultPort = 8000;
  // WhatsApp replies run as background work after the HTTP response, so keep the instance awake a while.
  sleepAfter = "10m";

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    const vars: Record<string, string> = {};
    for (const name of PASS_THROUGH) {
      const value = env[name];
      if (value) vars[name] = value;
    }
    this.envVars = vars;
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    // One instance is enough for the pilot: every request goes to the same container.
    return getContainer(env.HANNA).fetch(request);
  },
};
