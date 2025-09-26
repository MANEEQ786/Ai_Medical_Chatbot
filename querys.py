from config import db_config
from datetime import datetime
import pandas as pd
from fastapi import HTTPException
from html_parser import parse_html_content, make_human_readable
import json

############################################
# Medical Data Retrieval & Processing
############################################

def process_dataframe(df: pd.DataFrame) -> str:
    """
    Converts a DataFrame into a human-readable string.
    """
    if df.empty:
        return "No data found."
    return df.to_string(index=False)

def get_medical_data(patient_account: int) -> str:
 
    conn, cursor = None, None
    df = pd.DataFrame(columns=['PATIENT_ACCOUNT', 'PATIENT_NOTE_RTF'])
    try:
        conn, cursor = db_config.Database.db_con_staging()

        query = f"""
        select a.* FROM  
        (SELECT top 25 PATIENT_ACCOUNT,PATIENT_NOTE_RTF, VISIT_DATE
        FROM AF_TBL_PATIENT_NOTE  
        WHERE PATIENT_ACCOUNT = 10011230
          AND SIGNED = 1 
          AND ISNULL(DELETED,0) = 0 
          AND ISNULL(PATIENT_NOTE_RTF,'') != '' order by visit_date desc) as a 
          order by a.visit_date asc;  
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        data = [tuple(row) for row in rows]
        if data:
            df = pd.DataFrame(data, columns=['PATIENT_ACCOUNT', 'PATIENT_NOTE_RTF', 'VISIT_DATE'])
        else:
            return "No medical data found."
    except Exception as e:
        raise HTTPException(status_code=500, detail="Error fetching medical data")
    finally:
        db_config.Database.db_disconnect(conn, cursor)
    
    all_parsed_texts = []
    for idx, row in df.iterrows():
        note = row['PATIENT_NOTE_RTF']
        visit_date = row['VISIT_DATE']
        
        if isinstance(visit_date, datetime):
            formatted_date = visit_date.strftime('%Y-%m-%d')
        else:
            formatted_date = str(visit_date).split(' ')[0]
        
        parsed_content = parse_html_content(note)          
        human_readable_text = make_human_readable(parsed_content)  
        formatted_text = (
            "=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-\n"
            f"Encounter Number: {idx + 1}\n"
            f"Visit Date: {formatted_date}\n"
            f"{human_readable_text}"
        )
        all_parsed_texts.append(formatted_text)

    concatenated_text = "\n".join(all_parsed_texts)
    return concatenated_text

############################################
# Non-Medical (Financial) Data Retrieval & Processing
############################################

def get_financial_data(patient_account: int):
    data_frames = []
    query = f"""
    

----------------DEMOGRAPHICS--------------
SELECT CONCAT('MARITAL_STATUS: ',MARITAL_STATUS,
    ' | LANGUAGE: ',ISNULL(LANGUAGES,'NO LANGUAGE FOUND'),
    ' | GENDER: ',ISNULL(GENDER,'MISSING GENDER'),
    ' | AGE: ',DATEDIFF(YEAR,DATE_OF_BIRTH,GETDATE())) AS SECTION_DATA,
    '**PATIENT DEMOGRAPHICS**' AS SECTION
FROM PATIENT AS PT WITH (NOLOCK,NOWAIT) 
WHERE PT.PATIENT_ACCOUNT={patient_account};
------------------ FUTURE APPOINTMENTS-------
SELECT 
    CONCAT('APPOINTMENT_DATE: ',APT.APPOINTMENT_DATE_TIME,
    ' | APPOINTMENT_TIME: ',APT.TIME_FROM,
    ' | APPOINTMENT_REASON: ',AR.REASON_DESCRIPTION,
    ' | APPOINTMENT_STATUS: ',ST.APPOINTMENT_STATUS_DESCRIPTION) AS SECTION_DATA,
    '**PATIENT FUTURE APPOINTMENT**' AS SECTION
FROM APPOINTMENTS AS APT WITH (NOLOCK,NOWAIT)
LEFT JOIN APPOINTMENT_REASONS AS AR WITH (NOLOCK,NOWAIT)
ON APT.REASON_ID = AR.REASON_ID
JOIN APPOINTMENT_STATUS AS ST WITH (NOLOCK,NOWAIT)
ON APT.APPOINTMENT_STATUS_ID = ST.APPOINTMENT_STATUS_ID
WHERE PATIENT_ACCOUNT={patient_account}
AND CONVERT(DATE,APT.APPOINTMENT_DATE_TIME)>= CONVERT(DATE,GETDATE());
-------------------CLAIM PAYMENTS HISTORY--------
WITH CTE AS(
SELECT 
        CONCAT(
            'CLAIM_NO: ', C.CLAIM_NO,
			' | DATE_OF_SERVICE: ', C.DOS,
            ' | CLAIM_AMOUNT: ', C.CLAIM_TOTAL,
            ' | CLAIM_PAID_AMOUNT: ', C.AMT_PAID,
            ' | CLAIM_DUE_AMOUNT: ', C.AMT_DUE,
			' | CLAIM_ADJUSTMENT ', C.ADJUSTMENT,
			' | PRIMARY_INSURANCE_PAYMENT: ', C.PRI_INS_PAYMENT,
			' | SECONDARY_INSURANCE_PAYMENT: ', C.SEC_INS_PAYMENT,
			' | OTHER_INSURANCE_PAYMENT: ', C.OTH_INS_PAYMENT,
			' | PATIENT_PAYMENT: ', C.PATIENT_PAYMENT,
			' | LAST_PAYMENT_DATE: ',CP.DATE_ENTRY,
            ' | LAST_PAYMENT: ',CP.Amount_Paid,
            ' | PAYMENT_SOURCE: ',
                CASE UPPER(CP.PAYMENT_SOURCE)
                    WHEN '1' THEN 'PRIMARY INSURANCE'
                    WHEN '2' THEN 'SECONDARY INSURANCE'
                    WHEN '3' THEN 'OTHER INSURANCE'
                    WHEN 'P' THEN 'PATIENT'
                    WHEN 'L' THEN 'ATTORNEY'
                    WHEN 'K' THEN 'COLLECTION'
                    WHEN 'A' THEN 'INSURANCE ADJ'
                    WHEN 'W' THEN 'WRITE OFF/ADJ'
                    WHEN 'C' THEN 'COPAY'
                    WHEN 'Z' THEN 'OTHER ADJUSTMENT'
                    WHEN 'D' THEN 'DORMANT ADJUSTMENT'
                    WHEN 'T' THEN 'CLIENT PAYMENT'
                    ELSE ''
                END
        ) AS  SECTION_DATA,'**CLAIM PAYMENT DETAILS**' AS SECTION,
		ROW_NUMBER() OVER ( PARTITION BY C.CLAIM_NO ORDER BY CP.DATE_ENTRY DESC) AS RN
    FROM CLAIMS AS C WITH (NOLOCK,NOWAIT)
    LEFT JOIN CLAIM_PAYMENTS AS CP WITH (NOLOCK,NOWAIT) ON C.CLAIM_NO = CP.CLAIM_NO AND ISNULL(CP.DELETED, 0) = 0
    WHERE C.PATIENT_ACCOUNT = {patient_account} AND ISNULL(C.DELETED, 0) = 0)


	SELECT SECTION_DATA,SECTION FROM CTE WHERE RN=1;


----------------PATIENT INSURANCE INFORMATION------------
SELECT 
    CONCAT(
        'INSURANCE_TYPE: ',CASE UPPER(PT_INS.PRI_SEC_OTH_TYPE) WHEN 'P' THEN 'PRIMARY' WHEN 'S' THEN 'SECONDARY' WHEN 'O' THEN 'OTHER' ELSE 'OTHER' END,
        ' | POLICY_NUMBER: ',PT_INS.POLICY_NUMBER,
        ' | INSURANCE_PAYER: ',IP.INSPAYER_DESCRIPTION,
        ' | INSURANCE_NAME: ',INS_N.INSNAME_DESCRIPTION,
        ' | INSURANCE_GROUP: ',IG.INSGROUP_NAME
    ) AS SECTION_DATA,
    '**PATIENT INSURANCE INFORMATION**' AS SECTION
FROM PATIENT_INSURANCE AS PT_INS WITH (NOLOCK,NOWAIT)
JOIN INSURANCES AS INS WITH (NOLOCK,NOWAIT) ON PT_INS.INSURANCE_ID=INS.INSURANCE_ID AND ISNULL(INS.DELETED,0)=0
JOIN INSURANCE_PAYERS AS IP WITH (NOLOCK,NOWAIT) ON IP.INSPAYER_ID=INS.INSPAYER_ID AND ISNULL(IP.DELETED,0)=0
JOIN INSURANCE_NAMES AS INS_N WITH (NOLOCK,NOWAIT) ON INS_N.INSNAME_ID= IP.INSNAME_ID AND ISNULL(INS_N.DELETED,0)=0
JOIN INSURANCE_GROUPS AS IG WITH (NOLOCK,NOWAIT) ON IG.INSGROUP_ID= INS_N.INSGROUP_ID AND ISNULL(IG.DELETED,0)=0
WHERE PT_INS.PATIENT_ACCOUNT={patient_account}
AND ISNULL(PT_INS.DELETED,0)=0;


-- APPOINTMENT HISTORY WITH APPOINTMENT MISSED RATIO APPENDED
SELECT CONCAT('NUMBER OF ', ST.APPOINTMENT_STATUS_DESCRIPTION, ' APPOINTMENTS: ', COUNT(*)) AS SECTION_DATA,
    '**PATIENT APPOINTMENT HISTORY**' AS SECTION
FROM APPOINTMENTS AS APT WITH (NOLOCK,NOWAIT)
JOIN APPOINTMENT_STATUS AS ST WITH (NOLOCK,NOWAIT)
ON APT.APPOINTMENT_STATUS_ID = ST.APPOINTMENT_STATUS_ID
WHERE APT.PATIENT_ACCOUNT = {patient_account}
AND ISNULL(APT.DELETED, 0) = 0
GROUP BY ST.APPOINTMENT_STATUS_DESCRIPTION

UNION ALL

SELECT CONCAT('APPOINTMENT MISSED RATIO: ',
            CONVERT(VARCHAR(20), ROUND((SUM(CASE WHEN ST.APPOINTMENT_STATUS_DESCRIPTION IN ('CANCELLED', 'NO SHOW') THEN 1 ELSE 0 END) * 100.0)
                    / COUNT(*), 2)),
            '%') AS SECTION_DATA,
    '**PATIENT APPOINTMENT HISTORY**' AS SECTION
FROM APPOINTMENTS AS APT WITH (NOLOCK,NOWAIT)
JOIN APPOINTMENT_STATUS AS ST WITH (NOLOCK,NOWAIT)
ON APT.APPOINTMENT_STATUS_ID = ST.APPOINTMENT_STATUS_ID
WHERE APT.PATIENT_ACCOUNT = {patient_account}
AND ISNULL(APT.DELETED, 0) = 0;

---------------PATIENT  PHARMACY INFO-------------
SELECT CONCAT(
'PATIENT_PHARMAY_NAME: ',PHARMACY_NAME,
' | PHARMACY_ADDRESS: ',PHARMACY_ADDRESS) AS SECTION_DATA, '**PATIENT PHARMACY INFO**' AS SECTION
FROM PHARMACIES PH WITH (NOLOCK,NOWAIT)
INNER JOIN PATIENT P WITH (NOLOCK,NOWAIT) ON (PH.PHARMACY_CODE = P.PHARMACY_ID)    
WHERE P.PATIENT_ACCOUNT = {patient_account}
AND ISNULL(PH.DELETED,0)=0;
---------------PATIENT FAMILY STRUCTURE------------
SELECT CONCAT(
'RELATIONSHIP: ',RELATIONSHIP,
' | STATUS: ',CASE ISNULL(ISDECEASED,0) WHEN 0 THEN 'ALIVE' ELSE 'DECEASED' END,
 '| DIAGNOSIS_HISTORY: ',CASE ISNULL(FAMILYHISTORY_DIAGNOSIS_DESCRIPTION,'') WHEN '' THEN 'NO DATA' ELSE FAMILYHISTORY_DIAGNOSIS_DESCRIPTION END) AS SECTION_DATA,
 '**PATIENT FAMILY**' AS SECTION
 FROM AF_TBL_FAMILY_HISTORY_STRUCTURE WITH (NOLOCK,NOWAIT)   
 WHERE PATIENT_ACCOUNT={patient_account} AND ISNULL(DELETED,0)=0;
 
 ----------DEDUCTIBLE------------
 SELECT TOP 1 concat('DEDUCTIBLE: ', ISNULL(DEDUCTIBLE, 0))  AS SECTION_DATA
 ,'**DEDUCTIBLE**' AS SECTION
 FROM     HIPAA_270_REQUEST WITH (NOLOCK,NOWAIT)          
 WHERE    PARENT_S_NO = CONVERT(VARCHAR(20), (SELECT TOP 1 APPOINTMENT_ID FROM APPOINTMENTS WITH (NOLOCK,NOWAIT)  WHERE PATIENT_ACCOUNT={patient_account} AND ISNULL(DELETED,0)=0 ORDER BY APPOINTMENT_DATE_TIME DESC))---'10092844465'                
 AND      PATIENT_ACCOUNT =(SELECT TOP 1 P_INS.PATIENT_ACCOUNT                
                         FROM   PATIENT_INSURANCE P_INS WITH (NOLOCK,NOWAIT)                 
                                 WHERE  P_INS.PATIENT_ACCOUNT = HIPAA_270_REQUEST.PATIENT_ACCOUNT                
                                 AND    P_INS.PRI_SEC_OTH_TYPE = 'P'                
                                 AND    ISNULL(P_INS.DELETED, 0) = 0 
								)
ORDER BY INQUIRY_DATE DESC;

 ----------COPAY------------

SELECT CONCAT('COPAY: ',
CASE                
   WHEN EXISTS                
                   (                
                 SELECT TOP 1    COPAY                
                            FROM     CASHREGISTER               
                            WHERE    DOS = (SELECT TOP 1 APPOINTMENT_DATE_TIME  FROM APPOINTMENTS WITH (NOLOCK,NOWAIT)  WHERE PATIENT_ACCOUNT={patient_account} AND ISNULL(DELETED,0)=0 ORDER BY APPOINTMENT_DATE_TIME DESC)               
                            AND      APPOINTMENT_ID = (SELECT TOP 1 APPOINTMENT_ID FROM APPOINTMENTS WITH (NOLOCK,NOWAIT)  WHERE PATIENT_ACCOUNT={patient_account} AND ISNULL(DELETED,0)=0 ORDER BY APPOINTMENT_DATE_TIME DESC)                
                            ORDER BY CREATED_DATE ASC )                
   THEN                
                   (                
                            SELECT TOP 1                
                    COPAY                
                            FROM     CASHREGISTER                
                            WHERE    DOS = (SELECT TOP 1 APPOINTMENT_DATE_TIME  FROM APPOINTMENTS WITH (NOLOCK,NOWAIT)  WHERE PATIENT_ACCOUNT={patient_account} AND ISNULL(DELETED,0)=0 ORDER BY APPOINTMENT_DATE_TIME DESC)                
                            AND      APPOINTMENT_ID = (SELECT TOP 1 APPOINTMENT_ID FROM APPOINTMENTS WITH (NOLOCK,NOWAIT)  WHERE PATIENT_ACCOUNT={patient_account} AND ISNULL(DELETED,0)=0 ORDER BY APPOINTMENT_DATE_TIME DESC)                
                            ORDER BY CREATED_DATE ASC )                
   ELSE ISNULL( (        
                  SELECT TOP 1                
                         ISNULL(CONVERT(VARCHAR, CI.CO_PAYMENT), '')                
                  FROM   PATIENT_INSURANCE CI WITH (NOLOCK,NOWAIT) ,                
                         INSURANCES I,INSURANCE_PAYERS IP WITH (NOLOCK,NOWAIT)                
                         WHERE  CI.PATIENT_ACCOUNT = {patient_account}                
                         AND    CI.INSURANCE_ID = I.INSURANCE_ID                
                         AND    I.INSPAYER_ID = IP.INSPAYER_ID                
                         AND    ISNULL(IP.DELETED, '0') != '1'                
                         AND    ISNULL(I.DELETED, '0') != '1'                
                         AND    (                
                                       ISNULL(CI.TERMINATION_DATE, GETDATE()) >= GETDATE()                
                                OR     CONVERT(VARCHAR, CI.TERMINATION_DATE, 101) = '01/01/1900' )                
                         AND    ISNULL(CI.DELETED, '0') != '1'                
                         AND    PRI_SEC_OTH_TYPE = 'P' ), 0 )                
END) AS SECTION_DATA, '**COPAY**' AS SECTION;

 ----------PATIENT BALANCE------------
SELECT CONCAT('PATIENT_BALANCE: ',ISNULL(                
              (                
                     SELECT SUM(AMT_DUE)                
                     FROM   CLAIMS WITH (NOLOCK,NOWAIT)                 
                     WHERE  PATIENT_ACCOUNT = {patient_account}               
                     AND    ISNULL(CLAIMS.DELETED, 0) != 1                          
                     AND    PAT_STATUS IN ( 'N',                
                                           'R',                
                                           'B',                
                                           'C',                
                                           'D' ) ), ISNULL(                
              (                
                     SELECT SUM(AMOUNT_OVER_PAID)                
                     FROM   MIS_TBL_CLAIM_NEGATIVE_BALANCE NBC  WITH (NOLOCK,NOWAIT)               
                     JOIN   CLAIMS WITH (NOLOCK,NOWAIT)                 
                     ON     NBC.CLAIM_NO = CLAIMS.CLAIM_NO                
                     WHERE  CLAIMS.PATIENT_ACCOUNT = {patient_account}                
                     AND    NBC.PAYMENT_SOURCE = 'P'                
                     AND    ISNULL(CLAIMS.DELETED, 0) <> 1                
                     AND    ISNULL(NBC.DELETED, 0) <> 1                
                     AND    ISNULL(CLAIMS.AMT_DUE, 0.00) < '0.00' ), 0 ) )) AS SECTION_DATA,'**PATIENT_BALANCE**' AS SECTION;

----------------------------------------------------------
  
"""
    try:
        conn, cursor = db_config.Database.db_con_staging()
        cursor.execute(query)
        df_count = 1
        while True:
            rows = cursor.fetchall()
            # Retrieve column names from cursor.description.
            columns = [desc[0] for desc in cursor.description]
            temp_df = pd.DataFrame(rows, columns=columns)
            data_frames.append(temp_df)
            df_count += 1
            if not cursor.nextset():
                break
        db_config.Database.db_disconnect(conn, cursor)
        return data_frames
    except Exception as e:
        print("Error in get_financial_data:", e)
        raise HTTPException(status_code=500, detail="Error fetching financial data")

def clean_financial_data(patient_account: int) -> str:
    try:
        clean_data = ''
        data_frames = get_financial_data(patient_account)
        for i, df in enumerate(data_frames):
            df.columns = df.columns.str.upper()

            for i, row in df.iterrows():
                if 'SECTION' in df.columns and 'SECTION_DATA' in df.columns:

                    if i == 0:
                        clean_data += str(row['SECTION']) + '\n'
                    clean_data += str(row['SECTION_DATA']) + '\n'
                elif 'PAYMENT_DETAILS' in df.columns:

                    clean_data += str(row['PAYMENT_DETAILS']) + '\n'
            clean_data += "------------------------------------\n\n"
        
        return clean_data
    except Exception as e:
        return "No non-medical data found."


############################################
# Unified Patient Data Retrieval
############################################

def get_all_patient_data(patient_account: int) -> dict:
    import os
    
    medical = get_medical_data(patient_account)
    non_medical = clean_financial_data(patient_account)
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    medical_file_path = os.path.join(script_dir, f"medical_data_{patient_account}.txt")
    non_medical_file_path = os.path.join(script_dir, f"non_medical_data_{patient_account}.txt")
    
    try:
        with open(medical_file_path, "w", encoding="utf-8") as med_file:
            med_file.write(medical)
        
        with open(non_medical_file_path, "w", encoding="utf-8") as non_med_file:
            non_med_file.write(non_medical)
        
    except Exception as e:
        raise
    
    return {
        "medical": medical,
        "non_medical": non_medical
    }






