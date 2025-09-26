
import re
import json

def format_ruby_hash_data_cch(patient_data):
    output = ["PATIENT DATA"]
    output.append("="*30)
    
    # Check if it's already a dictionary
    if isinstance(patient_data, dict):
        data_dict = patient_data
    else:
        # Try to parse as JSON first
        try:
            data_str = str(patient_data)
            # The data appears to be double-encoded JSON.
            # First, load it as a string, then load that string as JSON.
            decoded_str = json.loads(data_str)
            parsed_data = json.loads(decoded_str)
            print(f"DEBUG - Successfully parsed patient data as JSON")
            
            # Handle both single object and array of objects
            if isinstance(parsed_data, list):
                if len(parsed_data) > 0:
                    data_dict = parsed_data[0]  # Take the first patient record
                    print(f"DEBUG - Found {len(parsed_data)} patient records, processing the first one")
                else:
                    print(f"DEBUG - Empty patient data array")
                    output.append("No patient data found")
                    return "\n".join(output)
            else:
                data_dict = parsed_data
                
        except json.JSONDecodeError:
            print(f"DEBUG - Failed to parse as JSON, trying regex approach")
            return format_ruby_hash_with_regex(patient_data)
    
    # Extract basic patient information
    if "id" in data_dict:
        output.append(f"Patient ID: {data_dict['id']}")
    
    if "chart_number" in data_dict:
        output.append(f"Chart Number: {data_dict['chart_number']}")
    
    if "account_number" in data_dict and data_dict["account_number"]:
        output.append(f"Account Number: {data_dict['account_number']}")
    
    if "marital_status" in data_dict and data_dict["marital_status"]:
        output.append(f"Marital Status: {data_dict['marital_status']}")
        
    if "race" in data_dict and data_dict["race"]:
        output.append(f"Race: {data_dict['race']}")
    
    # Extract contact information
    if "contact" in data_dict and isinstance(data_dict["contact"], dict):
        contact = data_dict["contact"]
        output.append("\nContact Information:")
        output.append("-"*20)
        
        if "age" in contact:
            output.append(f"Age: {contact['age']}")
        
        if "first_name" in contact:
            output.append(f"First Name: {contact['first_name']}")
        
        if "last_name" in contact:
            output.append(f"Last Name: {contact['last_name']}")
        
        if "gender" in contact:
            output.append(f"Gender: {contact['gender']}")
    
    # Extract medications with detailed information
    output.append("\nMedications:")
    output.append("-"*20)
    
    if "medications" in data_dict and isinstance(data_dict["medications"], list):
        medications = data_dict["medications"]
        if medications:
            for i, med in enumerate(medications, 1):
                output.append(f"{i}. {med.get('drug_name', 'Unknown Medication')}")
                
                if "strength_description" in med and med["strength_description"]:
                    output.append(f"   Strength: {med['strength_description']}")
                
                if "frequency_description" in med and med["frequency_description"]:
                    output.append(f"   Frequency: {med['frequency_description']}")
                
                if "prescription_instructions" in med and med["prescription_instructions"]:
                    output.append(f"   Instructions: {med['prescription_instructions']}")
                
                if "effective_from" in med and med["effective_from"]:
                    output.append(f"   Prescribed Date: {med['effective_from']}")
        else:
            output.append("No medications found")
    else:
        output.append("No medications found")
    
    # Extract problems
    output.append("\nProblems:")
    output.append("-"*20)
    
    if "problems" in data_dict and isinstance(data_dict["problems"], list):
        problems = data_dict["problems"]
        if problems:
            for i, prob in enumerate(problems, 1):
                output.append(f"{i}. {prob.get('name', 'Unknown Problem')}")
                
                if "description" in prob and prob["description"]:
                    output.append(f"   Description: {prob['description']}")
        else:
            output.append("No problems found")
    else:
        output.append("No problems found")
    
    # Extract findings
    output.append("\nFindings:")
    output.append("-"*20)
    
    if "findings" in data_dict and isinstance(data_dict["findings"], list):
        findings = data_dict["findings"]
        if findings:
            for i, finding in enumerate(findings, 1):
                output.append(f"{i}. {finding.get('name', 'Unknown Finding')}")
        else:
            output.append("No findings found")
    else:
        output.append("No findings found")
    
    # Extract procedures
    output.append("\nProcedures:")
    output.append("-"*20)
    
    if "procedures" in data_dict and isinstance(data_dict["procedures"], list):
        procedures = data_dict["procedures"]
        if procedures:
            for i, proc in enumerate(procedures, 1):
                output.append(f"{i}. {proc.get('procedure_description', 'Unknown Procedure')}")
                
                if "modifier_description" in proc and proc["modifier_description"]:
                    output.append(f"   Modifier: {proc['modifier_description']}")
        else:
            output.append("No procedures found")
    else:
        output.append("No procedures found")
    
    # Extract Chief Complaints
    output.append("\nChief Complaints:")
    output.append("-"*20)
    
    if "chief_complaints" in data_dict and isinstance(data_dict["chief_complaints"], list):
        chief_complaints = data_dict["chief_complaints"]
        if chief_complaints:
            for i, complaint in enumerate(chief_complaints, 1):
                # Handle both string and dict formats
                if isinstance(complaint, str):
                    # Wrap long text for better readability
                    if len(complaint) > 100:
                        output.append(f"{i}. {complaint[:100]}...")
                        output.append(f"   Full text: {complaint}")
                    else:
                        output.append(f"{i}. {complaint}")
                else:
                    output.append(f"{i}. {str(complaint)}")
        else:
            output.append("No chief complaints found")
    else:
        output.append("No chief complaints found")
    
    # Extract History of Present Illness (HPI)
    output.append("\nHistory of Present Illness (HPI):")
    output.append("-"*20)
    
    if "hpi" in data_dict and isinstance(data_dict["hpi"], list):
        hpi_items = data_dict["hpi"]
        if hpi_items:
            for i, hpi_item in enumerate(hpi_items, 1):
                if isinstance(hpi_item, str):
                    output.append(f"{i}. {hpi_item}")
                else:
                    output.append(f"{i}. {str(hpi_item)}")
        else:
            output.append("No HPI information found")
    else:
        output.append("No HPI information found")
    
    # Extract Review of Systems (ROS)
    output.append("\nReview of Systems (ROS):")
    output.append("-"*20)
    
    if "ros" in data_dict and isinstance(data_dict["ros"], list):
        ros_items = data_dict["ros"]
        if ros_items:
            for i, ros_item in enumerate(ros_items, 1):
                if isinstance(ros_item, str):
                    output.append(f"{i}. {ros_item}")
                else:
                    output.append(f"{i}. {str(ros_item)}")
        else:
            output.append("No ROS information found")
    else:
        output.append("No ROS information found")
    
    # Extract Physical Examination
    output.append("\nPhysical Examination:")
    output.append("-"*20)
    
    if "physical_exams" in data_dict and isinstance(data_dict["physical_exams"], list):
        physical_exams = data_dict["physical_exams"]
        if physical_exams:
            for i, exam in enumerate(physical_exams, 1):
                if isinstance(exam, str):
                    output.append(f"{i}. {exam}")
                else:
                    output.append(f"{i}. {str(exam)}")
        else:
            output.append("No physical examination findings found")
    else:
        output.append("No physical examination findings found")
    
    # Extract Plan Comments
    output.append("\nPlan/Treatment Comments:")
    output.append("-"*20)
    
    if "plan_comments" in data_dict and isinstance(data_dict["plan_comments"], list):
        plan_comments = data_dict["plan_comments"]
        if plan_comments:
            for i, plan in enumerate(plan_comments, 1):
                if isinstance(plan, str):
                    # Wrap long text for better readability
                    if len(plan) > 100:
                        output.append(f"{i}. {plan[:100]}...")
                        output.append(f"   Full text: {plan}")
                    else:
                        output.append(f"{i}. {plan}")
                else:
                    output.append(f"{i}. {str(plan)}")
        else:
            output.append("No plan comments found")
    else:
        output.append("No plan comments found")
    
    print(output)
    print("Patient data parser executed successfully")
    return "\n".join(output)

def format_ruby_hash_with_regex(ruby_data):
    """
    Enhanced function to handle Ruby hash formatted data using regex patterns.
    Provides comprehensive data extraction similar to JSON parser.
    """
    # Handle case where ruby_data might be wrapped in JSON string
    if isinstance(ruby_data, str):
        # Remove JSON string wrapper if present
        if ruby_data.startswith('"') and ruby_data.endswith('"'):
            ruby_data = ruby_data[1:-1]  # Remove outer quotes
            # Unescape JSON-escaped quotes
            ruby_data = ruby_data.replace('\\"', '"')
    
    data_str = str(ruby_data)
    print(f"DEBUG - Using enhanced regex-based Ruby hash parser")
    print(f"DEBUG - First 100 chars: {data_str[:100]}")
    print(f"DEBUG - Data length: {len(data_str)}")
    
    output = ["PATIENT DATA"]
    output.append("="*30)
    
    # Extract basic patient information
    id_match = re.search(r':id\s*=>\s*["\']([^"\']+)["\']', data_str)
    if id_match:
        output.append(f"Patient ID: {id_match.group(1)}")
    
    chart_match = re.search(r':chart_number\s*=>\s*["\']([^"\']+)["\']', data_str)
    if chart_match:
        output.append(f"Chart Number: {chart_match.group(1)}")
    
    account_match = re.search(r':account_number\s*=>\s*["\']?([^"\'}\s,]+)["\']?', data_str)
    if account_match and account_match.group(1).lower() != 'nil':
        output.append(f"Account Number: {account_match.group(1)}")
    
    marital_match = re.search(r':marital_status\s*=>\s*["\']?([^"\'}\s,]+)["\']?', data_str)
    if marital_match and marital_match.group(1).lower() != 'nil':
        output.append(f"Marital Status: {marital_match.group(1)}")
        
    race_match = re.search(r':race\s*=>\s*["\']([^"\']+)["\']', data_str)
    if race_match:
        output.append(f"Race: {race_match.group(1)}")
    
    # Extract contact information
    contact_section = re.search(r':contact\s*=>\s*{([^}]+)}', data_str)
    if contact_section:
        contact_data = contact_section.group(1)
        output.append("\nContact Information:")
        output.append("-"*20)
        
        age_match = re.search(r':age\s*=>\s*(\d+)', contact_data)
        if age_match:
            output.append(f"Age: {age_match.group(1)}")
        
        first_name_match = re.search(r':first_name\s*=>\s*["\']([^"\']+)["\']', contact_data)
        if first_name_match:
            output.append(f"First Name: {first_name_match.group(1)}")
        
        last_name_match = re.search(r':last_name\s*=>\s*["\']([^"\']+)["\']', contact_data)
        if last_name_match:
            output.append(f"Last Name: {last_name_match.group(1)}")
        
        gender_match = re.search(r':gender\s*=>\s*["\']([^"\']+)["\']', contact_data)
        if gender_match:
            output.append(f"Gender: {gender_match.group(1)}")
    
    # Extract comprehensive medications information
    output.append("\nMedications:")
    output.append("-"*20)
    
    # Extract medications array using more sophisticated regex
    medications_match = re.search(r':medications\s*=>\s*\[(.*?)\](?=\s*,\s*:problems)', data_str, re.DOTALL)
    if medications_match:
        medications_str = medications_match.group(1)
        # Split individual medication entries
        medication_entries = re.findall(r'{[^{}]*(?:{[^{}]*}[^{}]*)*}', medications_str)
        
        if medication_entries:
            for i, med_entry in enumerate(medication_entries, 1):
                # Extract drug name
                drug_name_match = re.search(r':drug_name\s*=>\s*["\']([^"\']+)["\']', med_entry)
                if drug_name_match:
                    output.append(f"{i}. {drug_name_match.group(1)}")
                    
                    # Extract strength
                    strength_match = re.search(r':strength_description\s*=>\s*["\']([^"\']+)["\']', med_entry)
                    if strength_match:
                        output.append(f"   Strength: {strength_match.group(1)}")
                    
                    # Extract frequency
                    frequency_match = re.search(r':frequency_description\s*=>\s*["\']([^"\']+)["\']', med_entry)
                    if frequency_match:
                        output.append(f"   Frequency: {frequency_match.group(1)}")
                    
                    # Extract prescription instructions
                    instructions_match = re.search(r':prescription_instructions\s*=>\s*["\']([^"\']+)["\']', med_entry)
                    if instructions_match:
                        output.append(f"   Instructions: {instructions_match.group(1)}")
                    
                    # Extract effective date
                    effective_match = re.search(r':effective_from\s*=>\s*["\']([^"\']+)["\']', med_entry)
                    if effective_match:
                        output.append(f"   Prescribed Date: {effective_match.group(1)}")
        else:
            output.append("No medications found")
    else:
        output.append("No medications found")
    
    # Extract comprehensive problems information
    output.append("\nProblems:")
    output.append("-"*20)
    
    problems_match = re.search(r':problems\s*=>\s*\[(.*?)\](?=\s*,\s*:findings)', data_str, re.DOTALL)
    if problems_match:
        problems_str = problems_match.group(1)
        problem_entries = re.findall(r'{[^{}]*(?:{[^{}]*}[^{}]*)*}', problems_str)
        
        if problem_entries:
            for i, problem_entry in enumerate(problem_entries, 1):
                # Extract problem name
                name_match = re.search(r':name\s*=>\s*["\']([^"\']+)["\']', problem_entry)
                if name_match:
                    output.append(f"{i}. {name_match.group(1)}")
                    
                    # Extract description
                    desc_match = re.search(r':description\s*=>\s*["\']([^"\']+)["\']', problem_entry)
                    if desc_match:
                        output.append(f"   Description: {desc_match.group(1)}")
        else:
            output.append("No problems found")
    else:
        output.append("No problems found")
    
    # Extract comprehensive findings information
    output.append("\nFindings:")
    output.append("-"*20)
    
    findings_match = re.search(r':findings\s*=>\s*\[(.*?)\](?=\s*,\s*:procedures)', data_str, re.DOTALL)
    if findings_match:
        findings_str = findings_match.group(1)
        finding_entries = re.findall(r'{[^{}]*(?:{[^{}]*}[^{}]*)*}', findings_str)
        
        if finding_entries:
            for i, finding_entry in enumerate(finding_entries, 1):
                # Extract finding name
                name_match = re.search(r':name\s*=>\s*["\']([^"\']*)["\']', finding_entry)
                if name_match and name_match.group(1):  # Only show non-empty findings
                    output.append(f"{i}. {name_match.group(1)}")
        else:
            output.append("No findings found")
    else:
        output.append("No findings found")
    
    # Extract comprehensive procedures information
    output.append("\nProcedures:")
    output.append("-"*20)
    
    procedures_match = re.search(r':procedures\s*=>\s*\[(.*?)\]', data_str, re.DOTALL)
    if procedures_match:
        procedures_str = procedures_match.group(1)
        procedure_entries = re.findall(r'{[^{}]*(?:{[^{}]*}[^{}]*)*}', procedures_str)
        
        if procedure_entries:
            for i, proc_entry in enumerate(procedure_entries, 1):
                # Extract procedure description
                desc_match = re.search(r':procedure_description\s*=>\s*["\']([^"\']+)["\']', proc_entry)
                if desc_match:
                    output.append(f"{i}. {desc_match.group(1)}")
                    
                    # Extract modifier description
                    modifier_match = re.search(r':modifier_description\s*=>\s*["\']([^"\']+)["\']', proc_entry)
                    if modifier_match:
                        output.append(f"   Modifier: {modifier_match.group(1)}")
        else:
            output.append("No procedures found")
    else:
        output.append("No procedures found")
    
    # Extract Chief Complaints
    output.append("\nChief Complaints:")
    output.append("-"*20)
    
    chief_complaints_match = re.search(r':chief_complaints\s*=>\s*\[(.*?)\](?=\s*,\s*:|$)', data_str, re.DOTALL)
    if chief_complaints_match:
        complaints_str = chief_complaints_match.group(1)
        # Extract quoted strings for chief complaints with better handling of nested quotes
        complaint_entries = re.findall(r'"([^"]*(?:""[^"]*)*)"', complaints_str)
        
        if complaint_entries:
            for i, complaint in enumerate(complaint_entries, 1):
                if complaint.strip():  # Only show non-empty complaints
                    # Clean up escaped quotes
                    clean_complaint = complaint.replace('""', '"')
                    if len(clean_complaint) > 100:
                        output.append(f"{i}. {clean_complaint[:100]}...")
                        output.append(f"   Full text: {clean_complaint}")
                    else:
                        output.append(f"{i}. {clean_complaint}")
        else:
            output.append("No chief complaints found")
    else:
        output.append("No chief complaints found")
    
    # Extract History of Present Illness (HPI)
    output.append("\nHistory of Present Illness (HPI):")
    output.append("-"*20)
    
    hpi_match = re.search(r':hpi\s*=>\s*\[(.*?)\](?=\s*,\s*:|$)', data_str, re.DOTALL)
    if hpi_match:
        hpi_str = hpi_match.group(1)
        # Extract quoted strings for HPI with better handling
        hpi_entries = re.findall(r'"([^"]*(?:""[^"]*)*)"', hpi_str)
        
        if hpi_entries:
            for i, hpi_item in enumerate(hpi_entries, 1):
                if hpi_item.strip():  # Only show non-empty HPI items
                    clean_hpi = hpi_item.replace('""', '"')
                    output.append(f"{i}. {clean_hpi}")
        else:
            output.append("No HPI information found")
    else:
        output.append("No HPI information found")
    
    # Extract Review of Systems (ROS)
    output.append("\nReview of Systems (ROS):")
    output.append("-"*20)
    
    ros_match = re.search(r':ros\s*=>\s*\[(.*?)\](?=\s*,\s*:|$)', data_str, re.DOTALL)
    if ros_match:
        ros_str = ros_match.group(1)
        # Extract quoted strings for ROS with better handling
        ros_entries = re.findall(r'"([^"]*(?:""[^"]*)*)"', ros_str)
        
        if ros_entries:
            for i, ros_item in enumerate(ros_entries, 1):
                if ros_item.strip():  # Only show non-empty ROS items
                    clean_ros = ros_item.replace('""', '"')
                    output.append(f"{i}. {clean_ros}")
        else:
            output.append("No ROS information found")
    else:
        output.append("No ROS information found")
    
    # Extract Physical Examination
    output.append("\nPhysical Examination:")
    output.append("-"*20)
    
    physical_exams_match = re.search(r':physical_exams\s*=>\s*\[(.*?)\](?=\s*}|$)', data_str, re.DOTALL)
    if physical_exams_match:
        exams_str = physical_exams_match.group(1)
        # Extract quoted strings for physical exams with better handling
        exam_entries = re.findall(r'"([^"]*(?:""[^"]*)*)"', exams_str)
        
        if exam_entries:
            for i, exam in enumerate(exam_entries, 1):
                if exam.strip():  # Only show non-empty exam findings
                    clean_exam = exam.replace('""', '"')
                    output.append(f"{i}. {clean_exam}")
        else:
            output.append("No physical examination findings found")
    else:
        output.append("No physical examination findings found")
    
    # Extract Plan Comments
    output.append("\nPlan/Treatment Comments:")
    output.append("-"*20)
    
    plan_comments_match = re.search(r':plan_comments\s*=>\s*\[(.*?)\](?=\s*,\s*:|$)', data_str, re.DOTALL)
    if plan_comments_match:
        plans_str = plan_comments_match.group(1)
        # Extract quoted strings for plan comments with better handling
        plan_entries = re.findall(r'"([^"]*(?:""[^"]*)*)"', plans_str)
        
        if plan_entries:
            for i, plan in enumerate(plan_entries, 1):
                if plan.strip():  # Only show non-empty plan comments
                    clean_plan = plan.replace('""', '"')
                    if len(clean_plan) > 100:
                        output.append(f"{i}. {clean_plan[:100]}...")
                        output.append(f"   Full text: {clean_plan}")
                    else:
                        output.append(f"{i}. {clean_plan}")
        else:
            output.append("No plan comments found")
    else:
        output.append("No plan comments found")
    
    print("Enhanced Ruby hash regex parser executed successfully")
    return "\n".join(output)
