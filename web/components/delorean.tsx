/** Side-view DeLorean silhouette, facing right. Drawn in currentColor; windows cut out with the page background. */
export function DeLorean({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 72 28" className={className} role="img" aria-label="DeLorean" fill="currentColor">
      {/* body: flat roof, steep windshield, long low wedge nose, vertical rear */}
      <path d="M2 20.5V14.2l3.2-1.2 9.8-1.6 6.6-4.6h12.5l10.4 4.4 14.7 1.6 9.8 1.4v5.2l-1.4 1.4H58.6a6.6 6.6 0 0 0-13.2 0H25.6a6.6 6.6 0 0 0-13.2 0H3.4z" />
      {/* side glass */}
      <path d="M23.2 9.4h10.9l7.2 3.4H18.4z" fill="var(--background)" />
      {/* door line and rear louvers */}
      <path d="M34 12.8v6M3.4 15h5M3.4 17h5" stroke="var(--background)" strokeWidth="0.9" fill="none" />
      {/* wheels */}
      <circle cx="19" cy="21.2" r="5.2" />
      <circle cx="52" cy="21.2" r="5.2" />
      <circle cx="19" cy="21.2" r="2.3" fill="var(--background)" />
      <circle cx="52" cy="21.2" r="2.3" fill="var(--background)" />
    </svg>
  );
}
