export interface RetryPolicy {
  attempts: number;
  /** Delay before the first retry, doubled on every further one. */
  baseDelayMs: number;
}

export class HttpError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

const DEFAULT_POLICY: RetryPolicy = { attempts: 3, baseDelayMs: 100 };

/** Only server errors and rate limiting are worth another try. */
function isRetryable(status: number): boolean {
  return status === 429 || status >= 500;
}

export class HttpClient {
  constructor(private readonly baseUrl: string, private readonly policy: RetryPolicy = DEFAULT_POLICY) {}

  async getJson<T>(path: string): Promise<T> {
    for (let attempt = 1; ; attempt++) {
      const response = await fetch(new URL(path, this.baseUrl), { headers: { accept: "application/json" } });
      if (response.ok) {
        return (await response.json()) as T;
      }
      if (attempt >= this.policy.attempts || !isRetryable(response.status)) {
        throw new HttpError(response.status, `GET ${path} failed`);
      }
      await new Promise((resolve) => setTimeout(resolve, this.policy.baseDelayMs * 2 ** (attempt - 1)));
    }
  }
}
