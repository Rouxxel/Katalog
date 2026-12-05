import "./Header.css";

interface HeaderProps {
  count: number;
}

/** Top bar: brand and library counter. The mode filter lives in the card catalogue. */
export function Header({ count }: HeaderProps) {
  const noun = count === 1 ? "SPECIMEN" : "SPECIMENS";
  return (
    <header className="katalog-header">
      <div className="katalog-header-inner">
        <a className="katalog-brand" href="/" aria-label="Katalog home">
          <img className="katalog-logo" src="/images/katalog_logo.png" alt="" width={44} height={44} />
          <div>
            <h1 className="katalog-wordmark">KATALOG</h1>
            <p className="katalog-motto">Archivum // Veritas</p>
          </div>
        </a>
        <p className="katalog-counter">{`${count} ${noun} INDEXED`}</p>
      </div>
    </header>
  );
}
