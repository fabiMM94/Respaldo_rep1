from datetime import datetime
from pathlib import Path
from sqlalchemy import text
import pandas as pd


class Queries:
    """SQL queries for data extraction and insertion."""

    def __init__(self, database: str):
        # Simple validation to avoid accidental injection
        assert database.isidentifier(), f"Invalid database name: {database}"

        self.Reuc_query = text(
            f"""
            SELECT [id], [Razón Social]
            FROM [{database}].[dbo].[Reuc]
        """
        )

        self.Msg_query = text(
            f"""
            SELECT [MsgID], [MsgDirectionID], [ExternalMsgID]
            FROM [{database}].[dbo].[Msg]
        """
        )

        self.get_sent_MsgIDs = text(
            f"""
            SELECT [ExternalMsgID]
            FROM [{database}].[dbo].[Msg]
            WHERE [MsgDirectionID] = 2
            AND [MsgTypeID] = 1
        """
        )

        self.insert_Msg = text(
            f"""
            INSERT INTO [{database}].[dbo].[Msg] (
                [MsgTypeID],
                [MsgDirectionID],
                [MsgChannelID],
                [ExternalMsgID],
                [MsgDate],
                [RegisteredByID],
                [SenderID],
                [Comment],
                [Url],
                [PdfUrl],
                [Confidential],
                [ResponseRequired],
                [RegisteredDate],
                [AiExtensionRequest],
                [AiModelSubmission],
                [AiDifferentTopic],
                [PdfInnerLink]

            )
            OUTPUT INSERTED.MsgID 
            VALUES (
                :MsgTypeID,
                :MsgDirectionID,
                :MsgChannelID,
                :ExternalMsgID,
                :MsgDate,
                :RegisteredByID,
                :SenderID,
                :Comment,
                :Url,
                :PdfUrl,
                :Confidential,
                :ResponseRequired,
                :RegisteredDate,
                :AiExtensionRequest,
                :AiModelSubmission,
                :AiDifferentTopic,
                :PdfInnerLink
            )
        """
        )

        self.insert_MsgAnnex = text(
            f"""
            INSERT INTO [{database}].[dbo].[MsgAnnex] (
                [MsgID],
                [FileName],
                [Attached],
                [FileUrl],
                [ExternalMsgID]
            )
            OUTPUT INSERTED.MsgAnnexID 
            VALUES (
                :MsgID,
                :FileName,
                :Attached,
                :FileUrl,
                :ExternalMsgID
            )
        """
        )

        self.insert_MsgRepliesTo = text(
            f"""
            INSERT INTO [{database}].[dbo].[MsgRepliesTo] (
                [MsgID],
                [RepliesToMsgID],
                [ExternalMsgID],
                [RepliesToExternalMsgID]
            ) 
            OUTPUT INSERTED.MsgRepliesToID 
            VALUES (
                :MsgID,
                :RepliesToMsgID,
                :ExternalMsgID,
                :RepliesToExternalMsgID
            )
        """
        )

        self.get_MsgID_by_external = text(
            f"""
            SELECT TOP 1 [MsgID]
            FROM [{database}].[dbo].[Msg]
            WHERE [ExternalMsgID] = :ExternalMsgID
            ORDER BY [MsgID] DESC
        """
        )

        self.get_id_by_social_name = text(
            f"""
            SELECT TOP 1 [id]
            FROM [{database}].[dbo].[Reuc]
            WHERE [Razón Social] = :RazonSocial
        """
        )
        self.update_record_ai_analysis = text(
            f"""
            UPDATE [{database}].[dbo].[Msg]
            SET
                AiExtensionRequest = CASE 
                    WHEN AiExtensionRequest IS NULL THEN :AiExtensionRequest
                    ELSE AiExtensionRequest
                END,
                AiModelSubmission = CASE 
                    WHEN AiModelSubmission IS NULL THEN :AiModelSubmission
                    ELSE AiModelSubmission
                END,
                AiDifferentTopic = CASE 
                    WHEN AiDifferentTopic IS NULL THEN :AiDifferentTopic
                    ELSE AiDifferentTopic
                END
            WHERE MsgID = :MsgID
            """
        )
        self.update_record_PdfInnerLink = text(
            f"""
            UPDATE [{database}].[dbo].[Msg]
            SET [PdfInnerLink] = :PdfInnerLink
            WHERE [MsgID] = :MsgID
            AND [PdfInnerLink] IS NULL
            """
        )
        self.get_all_msgs = text(
            f"""
                SELECT *
                FROM [{database}].[dbo].[Msg]
                ORDER BY [MsgID]
            """
        )


class RecordData:
    """Default values for a single record to be inserted in the DB."""

    def __init__(self):
        self.Msg = {
            "MsgID": None,
            "MsgTypeID": 1,
            "MsgDirectionID": 1,
            "MsgChannelID": 1,
            "ExternalMsgID": None,
            "MsgDate": None,
            "RegisteredByID": 14,
            "SenderID": None,
            "Comment": "Inserted from SQLAlchemy",
            "Url": None,
            "PdfUrl": None,
            "Confidential": False,
            "ResponseRequired": False,
            "RegisteredDate": datetime.now(),
            "AiExtensionRequest": None,
            "AiModelSubmission": None,
            "AiDifferentTopic": None,
            "PdfInnerLink": None,
        }

        self.MsgAnnex = {
            "MsgAnnexID": None,
            "MsgID": None,
            "FileName": None,
            "Attached": True,
            "FileUrl": None,
            "ExternalMsgID": None,
        }

        self.MsgRepliesTo = {
            "MsgRepliesToID": None,
            "MsgID": None,
            "RepliesToMsgID": None,
            "ExternalMsgID": None,
            "RepliesToExternalMsgID": None,
        }


class LogStructures:
    """Holds cumulative logs of all inserted records."""

    def __init__(self):
        self.Msg_log = {
            "MsgID": [],
            "MsgTypeID": [],
            "MsgDirectionID": [],
            "MsgChannelID": [],
            "ExternalMsgID": [],
            "MsgDate": [],
            "RegisteredByID": [],
            "SenderID": [],
            "Comment": [],
            "Url": [],
            "PdfUrl": [],
            "Confidential": [],
            "ResponseRequired": [],
            "RegisteredDate": [],
            "AiExtensionRequest": [],
            "AiModelSubmission": [],
            "AiDifferentTopic": [],
            "PdfInnerLink": [],
        }

        self.MsgAnnex_log = {
            "MsgAnnexID": [],
            "MsgID": [],
            "FileName": [],
            "Attached": [],
            "FileUrl": [],
            "ExternalMsgID": [],
        }

        self.MsgRepliesTo_log = {
            "MsgRepliesToID": [],
            "MsgID": [],
            "RepliesToMsgID": [],
            "ExternalMsgID": [],
            "RepliesToExternalMsgID": [],
        }

    # --- Log population methods ---
    def add_msg_entry(self, record: RecordData) -> None:
        for key in self.Msg_log:
            self.Msg_log[key].append(record.Msg[key])

    def add_msg_annex_entry(self, record: RecordData) -> None:
        for key in self.MsgAnnex_log:
            self.MsgAnnex_log[key].append(record.MsgAnnex[key])

    def add_msg_replies_to_entry(self, record: RecordData) -> None:
        for key in self.MsgRepliesTo_log:
            self.MsgRepliesTo_log[key].append(record.MsgRepliesTo[key])

    # --- Export ---
    def export_to_excel(self, path: Path) -> None:
        """Exports all logs to a single Excel workbook."""
        sheets = {
            "Msg": pd.DataFrame(self.Msg_log),
            "MsgAnnex": pd.DataFrame(self.MsgAnnex_log),
            "MsgRepliesTo": pd.DataFrame(self.MsgRepliesTo_log),
        }

        timestamp = datetime.now().strftime("%Y.%m.%d_%Hh%Mm%Ss")
        excel_file_path = path / f"{timestamp} Log.xlsx"

        with pd.ExcelWriter(excel_file_path, engine="openpyxl") as writer:
            for name, df in sheets.items():
                df.to_excel(writer, sheet_name=name, index=False)


if __name__ == "__main__":

    log = LogStructures()
    data = RecordData()

    for i in range(10):
        log.add_msg_entry(data)

    log.export_to_excel(Path("c:/"))
