"use client";

export default function Error({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div role="alert" className="py-6">
      <span className="font-bold text-accent-red">✗ this view crashed</span>
      <pre className="mt-2 whitespace-pre-wrap break-words text-xs">{error.message}</pre>
      <button className="mt-2 underline underline-offset-4" onClick={reset}>
        retry
      </button>
    </div>
  );
}
