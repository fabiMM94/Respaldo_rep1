import database as db
import emtp_scrapper
import queries_and_logs
import server_directories

# Directories Setup ------------------------------------------------------------

dir = server_directories.Directories()

# Database Connection ----------------------------------------------------------

db_conn = db.DatabaseConnection()

# Logging ----------------------------------------------------------------------

logs = queries_and_logs.LogStructures()

# EMTP Scrapper Execution ------------------------------------------------------

scrapper = emtp_scrapper.EmtpWebScrapper()
scrapper.run(db_conn, logs)

# Export Logs ------------------------------------------------------------------

logs.export_to_excel(dir.logs_files_path)
