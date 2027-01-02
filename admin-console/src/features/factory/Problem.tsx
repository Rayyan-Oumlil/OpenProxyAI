export const Problem = ({ error }: { error: unknown }) => (error ? <p role="alert">{error instanceof Error ? error.message : "That did not work"}</p> : null);
