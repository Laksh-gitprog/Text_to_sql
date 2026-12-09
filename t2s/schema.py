"""Schema text for the prompt: real columns from the DB plus short human descriptions."""

import sqlite3

from t2s.db import DB_PATH

TABLE_DESCRIPTIONS = {
    "Artist": "Music artists.",
    "Album": "Albums; each belongs to one artist.",
    "Track": "Individual songs sold in the store.",
    "Genre": "Music genres (Rock, Jazz, ...).",
    "MediaType": "File format of a track (MPEG, AAC, ...).",
    "Playlist": "Named playlists.",
    "PlaylistTrack": "Which tracks are on which playlist (many-to-many).",
    "Customer": "Store customers.",
    "Employee": "Store staff; sales support agents look after customers.",
    "Invoice": "One purchase by a customer. Dates range 2009-01-01 to 2013-12-22.",
    "InvoiceLine": "One track bought on an invoice.",
}

COLUMN_DESCRIPTIONS = {
    "Album.ArtistId": "FK -> Artist.ArtistId",
    "Track.AlbumId": "FK -> Album.AlbumId",
    "Track.GenreId": "FK -> Genre.GenreId",
    "Track.MediaTypeId": "FK -> MediaType.MediaTypeId",
    "Track.Milliseconds": "track length in milliseconds",
    "Track.Bytes": "file size in bytes",
    "Track.UnitPrice": "list price of the track in USD",
    "PlaylistTrack.PlaylistId": "FK -> Playlist.PlaylistId",
    "PlaylistTrack.TrackId": "FK -> Track.TrackId",
    "Customer.Company": "employer, NULL for most customers",
    "Customer.State": "state/province, NULL outside some countries",
    "Customer.SupportRepId": "FK -> Employee.EmployeeId, the customer's support agent",
    "Employee.Title": "job title, e.g. 'Sales Support Agent'",
    "Employee.ReportsTo": "FK -> Employee.EmployeeId, the manager",
    "Invoice.CustomerId": "FK -> Customer.CustomerId",
    "Invoice.InvoiceDate": "purchase timestamp, text 'YYYY-MM-DD HH:MM:SS'",
    "Invoice.BillingCountry": "country the invoice was billed to",
    "Invoice.Total": "invoice amount in USD (sum of its lines)",
    "InvoiceLine.InvoiceId": "FK -> Invoice.InvoiceId",
    "InvoiceLine.TrackId": "FK -> Track.TrackId",
    "InvoiceLine.UnitPrice": "price paid per unit in USD",
    "InvoiceLine.Quantity": "units bought (always 1 in this data)",
}


def schema_text(db_path=DB_PATH) -> str:
    conn = sqlite3.connect(db_path)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        lines = []
        for table in tables:
            lines.append(f"TABLE {table} -- {TABLE_DESCRIPTIONS.get(table, '')}")
            for _, col, ctype, _, _, pk in conn.execute(f'PRAGMA table_info("{table}")'):
                note = COLUMN_DESCRIPTIONS.get(f"{table}.{col}", "")
                if pk:
                    note = "primary key" + (f"; {note}" if note else "")
                lines.append(f"  {col} {ctype}" + (f" -- {note}" if note else ""))
            lines.append("")
        return "\n".join(lines)
    finally:
        conn.close()
