SET NOCOUNT ON;
SET XACT_ABORT ON;

-- The loader runs this only after every chunk import and row-count check succeeded and the bytes it
-- converted from each source file matched the manifest SHA-256. It attests those loader inputs only.
IF DB_NAME() <> N'$(ExpectedDatabase)'
   OR DB_NAME() IN (N'master', N'tempdb', N'model', N'msdb')
    THROW 50000, 'Connect to the intended existing user database.', 1;

IF OBJECT_ID(N'dbo.yfcc_$(DatasetSize)_load_receipt') IS NOT NULL
    THROW 50005, 'A load receipt already exists. No receipt was replaced.', 1;

BEGIN TRANSACTION;

CREATE TABLE dbo.yfcc_$(DatasetSize)_load_receipt
(
    receipt_version INT NOT NULL,
    dataset NVARCHAR(32) NOT NULL,
    documents_object_id INT NOT NULL,
    queries_object_id INT NOT NULL,
    groundtruth_object_id INT NOT NULL,
    base_sha256 CHAR(64) NOT NULL,
    queries_sha256 CHAR(64) NOT NULL,
    groundtruth_sha256 CHAR(64) NOT NULL,
    loaded_utc DATETIME2(0) NOT NULL
);

INSERT INTO dbo.yfcc_$(DatasetSize)_load_receipt
VALUES (1, N'yfcc-images-$(DatasetSize)',
        OBJECT_ID(N'dbo.yfcc_$(DatasetSize)_documents', N'U'),
        OBJECT_ID(N'dbo.yfcc_$(DatasetSize)_queries', N'U'),
        OBJECT_ID(N'dbo.yfcc_$(DatasetSize)_groundtruth', N'U'),
        '$(BaseSha256)', '$(QueriesSha256)', '$(GroundTruthSha256)', SYSUTCDATETIME());

COMMIT TRANSACTION;
