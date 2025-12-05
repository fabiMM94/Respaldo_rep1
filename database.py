import pandas as pd
from sqlalchemy import create_engine
from traitlets import Any
from queries_and_logs import Queries, RecordData
import server_directories
import pyodbc
import document_analysis


class DatabaseConnection:
    def __init__(self, server: server_directories.Directories = None):
        if server is None:
            server = server_directories.Directories()

        drivers = pyodbc.drivers()

        if "ODBC Driver 18 for SQL Server" in drivers:
            driver = "ODBC Driver 18 for SQL Server"
        elif "ODBC Driver 17 for SQL Server" in drivers:
            driver = "ODBC Driver 17 for SQL Server"
        else:
            sql_drivers = [d for d in drivers if "SQL Server" in d]
            if sql_drivers:
                driver = sql_drivers[-1]  # pick the newest of whatever exists
            else:
                raise RuntimeError(
                    "No SQL Server ODBC driver found. Install ODBC Driver 18 or 17."
                )

        self.server = server.server_name
        self.database = server.database_name

        self.conn_str = (
            f"mssql+pyodbc://@{self.server}/{self.database}"
            f"?driver={driver.replace(' ', '+')}"
            "&trusted_connection=yes"
            "&Encrypt=no"
            "&TrustServerCertificate=yes"
        )

        self.engine = create_engine(self.conn_str, fast_executemany=True)

    def Msg_record_exists(self, input_str: str) -> bool:
        df = pd.read_sql(Queries(self.database).Msg_query, self.engine)

        df["Combined"] = (
            df["MsgDirectionID"].astype(str) + "-" + df["ExternalMsgID"]
        )  # Create combined column to check uniqueness

        matches = df[
            df["Combined"].str.contains(f"1-{input_str}", case=False, na=False)
        ]

        if matches.empty:
            return False
        else:
            return True

    def insert_Msg_record(self, msg_record: RecordData = RecordData()) -> Any:
        with self.engine.begin() as conn:
            data_without_id = {k: v for k, v in msg_record.Msg.items() if k != "MsgID"}

            result = conn.execute(Queries(self.database).insert_Msg, data_without_id)
            msg_id = result.scalar_one()
        return msg_id

    def insert_MsgAnnex_record(self, annex_record: RecordData = RecordData()) -> Any:
        with self.engine.begin() as conn:
            data_without_id = {
                k: v for k, v in annex_record.MsgAnnex.items() if k != "MsgAnnexID"
            }

            result = conn.execute(
                Queries(self.database).insert_MsgAnnex, data_without_id
            )
            msg_annex_id = result.scalar_one()
        return msg_annex_id

    def insert_MsgRepliesTo_record(
        self, replies_to_record: RecordData = RecordData()
    ) -> Any:
        with self.engine.begin() as conn:
            data_without_id = {
                k: v
                for k, v in replies_to_record.MsgRepliesTo.items()
                if k != "MsgRepliesToID"
            }

            result = conn.execute(
                Queries(self.database).insert_MsgRepliesTo, data_without_id
            )
            msg_replies_to_id = result.scalar_one()
        return msg_replies_to_id

    def get_MsgID_by_correlative(self, external_id: str) -> Any | None:
        q = Queries(self.database).get_MsgID_by_external

        with self.engine.connect() as conn:
            result = conn.execute(
                q,
                {
                    "ExternalMsgID": external_id,
                },
            )
            MsgID = result.scalar_one_or_none()

        return MsgID

    def get_id_reuc_by_name(self, found_name: str) -> Any | None:

        q = Queries(self.database).get_id_by_social_name
        with self.engine.connect() as conn:
            result = conn.execute(
                q,
                {
                    "RazonSocial": found_name,
                },
            )
            ReucID = result.scalar_one_or_none()  # devuelve el primer valor o None
        return ReucID

    def get_sent_MsgIDs(self) -> list[str]:
        q = Queries(self.database).get_sent_MsgIDs
        with self.engine.connect() as conn:
            result = conn.execute(q)
            MsgIDs = [row[0] for row in result.fetchall()]
        return MsgIDs

    def update_record_ai_analysis(self, msg_id: int, ai: dict) -> None:
        """
        Actualiza columnas AI solo si están NULL.
        Espera un dict como:
        {
            "AiExtensionRequest": True/False,
            "AiModelSubmission": True/False,
            "AiDifferentTopic": True/False
        }
        """
        q = Queries(self.database).update_record_ai_analysis

        params = {
            "MsgID": msg_id,
            "AiExtensionRequest": ai.get("AiExtensionRequest"),
            "AiModelSubmission": ai.get("AiModelSubmission"),
            "AiDifferentTopic": ai.get("AiDifferentTopic"),
        }

        with self.engine.begin() as conn:
            conn.execute(q, params)

    def update_record_PdfInnerLink(self, msg_id: int, pdfinnerlink: str) -> int:
        """
        Actualiza Url en Msg solo si actualmente está NULL,
        identificando el registro por MsgID.
        Retorna la cantidad de filas afectadas (0 ó 1).
        """
        q = Queries(self.database).update_record_PdfInnerLink

        with self.engine.begin() as conn:
            result = conn.execute(
                q,
                {
                    "MsgID": msg_id,
                    "PdfInnerLink": pdfinnerlink,
                },
            )
            # return result.rowcount

    def get_all_msgs(self) -> list[dict]:
        q = Queries(self.database).get_all_msgs
        with self.engine.begin() as conn:
            results = conn.execute(q).fetchall()
            return [dict(r._mapping) for r in results]

    def update_ai_letter_status(self, msg_id: int) -> None:
        """
        Actualiza el estado de la carta AI a 'Analizado'.
        """
        pass


if __name__ == "__main__":

    db_conn = DatabaseConnection()
    print(db_conn.get_sent_MsgIDs())
