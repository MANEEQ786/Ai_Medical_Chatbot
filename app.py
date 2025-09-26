# Importing Global Modules
import re
import os
import time
import pytz
import atexit
import uuid
import tempfile
import json
from config.db_config import Database

from flask import Flask, request, jsonify, send_file, make_response

# Importing APScheduler
# from apscheduler.schedulers.background import BackgroundScheduler

from data_cache import (
    fetch_patient_data_with_cache, 
    get_cached_patient_data_cch, 
    cache_patient_data_from_request_cch,
    get_any_available_patient_data,
    cache_user_patient_association,
    cache_fallback_patient_data,
    test_redis_connection,
    get_cache_stats,
    clear_cache_by_pattern,
    redis_client,
    CACHE_TTL,
    CACHE_TTL_CCH,
    CACHE_TTL_FALLBACK
)
from transcription import transcribe_audio, allowed_file

# Importing Local Modules
from prompts import *
from simple_ruby_parser import format_ruby_hash_data_cch
from prompts import classify_query  
from custom_logger import (
    log_info,
    log_error,
    update_patient_data_metric,
    update_transcribe_metric,
    log_daily_stats,
    get_client_ip
)

app = Flask(__name__)

@app.route("/", methods=["GET"])
def index():
    return "CloudMed Bot / TalkEHR Bot is up and running!!", 200


@app.route("/patient_data_cch", methods=["POST"])
def get_patient_data_cch():
    req_uid = str(uuid.uuid4()) 
    start_time_total = time.time()
    client_ip = get_client_ip(request)  
    conv_hist=None

    data = request.get_json()
    if not data:
        log_error(f"UID {req_uid}: No JSON payload provided")
        return make_response(jsonify({"error": "No JSON payload provided"}), 400)

    # Log the raw request payload for debugging
    log_info(f"UID {req_uid}: Raw request payload: {json.dumps(data)}")

    doctors_query = data.get("doctors_query", None)
    ehr_user_id = data.get("ehr_user_id", None)
    patient_data = data.get("patient_data", None)
    
    log_info(f"UID {req_uid}: Received /patient_data_cch request from {client_ip}.")
    update_patient_data_metric(client_ip)

    # Validate required fields
    if doctors_query is None:
        log_error(f"UID {req_uid}: 'doctors_query' is missing in the payload")
        return make_response(jsonify({"error": "doctors_query missing in payload"}), 400)
    
    # Log user ID but don't require it
    if ehr_user_id is None:
        log_info(f"UID {req_uid}: 'ehr_user_id' is not provided, proceeding without user tracking")
    else:
        log_info(f"UID {req_uid}: Request for user ID: {ehr_user_id}")
    
    try:
        start_time = time.time()
        
        # Check if patient_data is provided in the request
        if patient_data:
            log_info(f"UID {req_uid}: Patient data found in request. Processing and caching it (this will replace any existing cached data).")
            log_info(f"UID {req_uid}: Patient data type: {type(patient_data)}")
            log_info(f"UID {req_uid}: Patient data preview: {str(patient_data)[:200]}...")
            
            try:
                # Handle different formats of patient_data
                if isinstance(patient_data, list):
                    # If patient_data is a list with string elements, extract the first string
                    if len(patient_data) > 0 and isinstance(patient_data[0], str):
                        log_info(f"UID {req_uid}: Patient data is a list with string element(s), extracting first element")
                        patient_data = patient_data[0]
                    else:
                        log_info(f"UID {req_uid}: Patient data is a list of non-string elements, converting to string")
                        patient_data = str(patient_data)
                elif isinstance(patient_data, dict):
                    log_info(f"UID {req_uid}: Patient data is already a dictionary")
                    # No conversion needed, it's already a dict
                elif isinstance(patient_data, str):
                    log_info(f"UID {req_uid}: Patient data received as string, attempting to parse as JSON")
                    # Try to parse as JSON
                    try:
                        # Check if it's a valid JSON string
                        json.loads(patient_data)
                    except json.JSONDecodeError as json_err:
                        log_info(f"UID {req_uid}: Patient data is not valid JSON, treating as Ruby hash")
                else:
                    log_info(f"UID {req_uid}: Patient data is not a string, list, or dict, converting to string")
                    patient_data = str(patient_data)
                
                # Parse the Ruby hash data
                formatted_patient_data = format_ruby_hash_data_cch(patient_data)
                print(f"Formatted Patient Data: {formatted_patient_data}")
                log_info(f"UID {req_uid}: Successfully formatted patient data")
                log_info(f"UID {req_uid}: Successfully parsed Ruby hash patient data to text format.")
            except Exception as parse_error:
                log_error(f"UID {req_uid}: Error parsing Ruby hash patient data: {parse_error}")
                # If parsing fails, use the original data with a warning
                formatted_patient_data = str(patient_data)
                formatted_patient_data = "WARNING: Failed to parse Ruby hash format. Raw data:\n" + formatted_patient_data
                log_error(f"UID {req_uid}: Using raw patient data due to parsing failure")
            
            # Cache the processed data for future requests (this replaces any existing cached data)
            cache_patient_data_from_request_cch({"medical": formatted_patient_data})
            medical_data = formatted_patient_data
            log_info(f"UID {req_uid}: Patient data cached successfully for 1 hour")
            
            # Also cache as fallback data for other endpoints
            cache_fallback_patient_data({"medical": formatted_patient_data})
            
        else:
            # No patient_data in request, try to retrieve from cache
            log_info(f"UID {req_uid}: No patient_data in request, attempting to retrieve from cache")
            
            # Try multiple cache strategies
            cached_data, cache_source = get_any_available_patient_data(ehr_user_id)
            
            if cached_data:
                end_time = time.time()
                log_info(f"UID {req_uid}: Data retrieved from {cache_source} successfully. Time: {end_time - start_time:.2f} seconds.")
                
                # Extract medical data based on cache source
                if cache_source == "cch_cache" and "medical" in cached_data:
                    medical_data = cached_data["medical"]
                elif cache_source in ["user_specific_cache", "fallback_cache"]:
                    if "medical" in cached_data:
                        medical_data = cached_data["medical"]
                    else:
                        # Fallback: use entire cached data as medical data
                        medical_data = str(cached_data)
                else:
                    medical_data = str(cached_data)
            else:
                log_error(f"UID {req_uid}: No patient data found in any cache and no patient_data provided in request.")
                return make_response(jsonify({
                    "error": "No patient data found in cache and no patient_data provided in request. First request must include patient_data field."
                }), 400)
    
        # Create prompt for the LLM using the medical data and doctor's query
        log_info(f"UID {req_uid}: Creating medical chatbot prompt with patient data")
        chatbot_prompt = Medi_chatbot_prompt_2(medical_history=medical_data, doctors_query=doctors_query, chat_history=None)

    except Exception as e:
        log_error(f"UID {req_uid}: Error processing patient data: {str(e)}")
        return make_response(jsonify({
            "error": "Error processing patient data. Please check your request format.",
            "details": str(e)
        }), 500)

    # Generate response from the LLM using the prepared prompt
    try:
        start_time = time.time()
        
        # Call the LLM to generate a response based on the patient data and doctor's query
        response_data = generate_response(chatbot_prompt)
        
        end_time = time.time()
        log_info(f"UID {req_uid}: Generated response from Gemini in {end_time - start_time:.2f} seconds.")
        
        # Truncate the response for logging purposes
        log_response = response_data[:100] + "..." if len(response_data) > 100 else response_data
        log_info(f"UID {req_uid}: Response preview: {log_response}")
    except Exception as e:
        log_error(f"UID {req_uid}: Error generating response from LLM: {str(e)}")
        return make_response(jsonify({
            "error": "Error generating response from language model. Please try again later.",
            "details": str(e)
        }), 500)

    # Calculate and log total processing time
    processing_time = time.time() - start_time_total
    log_info(f"UID {req_uid}: Successfully processed /patient_data_cch request in {processing_time:.2f} seconds")
    
    # Store conversation in database if ehr_user_id is provided
    if ehr_user_id:
        try:
            conversation_text = str({"user_query": doctors_query, "AI_response": response_data})
            Database.insert_chatbot_log(conversation_text, ehr_user_id, "patient_data_cch")
            log_info(f"UID {req_uid}: Conversation saved to database for user {ehr_user_id}")
        except Exception as db_error:
            log_error(f"UID {req_uid}: Failed to save conversation to database: {str(db_error)}")
    
    # Return the response as JSON
    return jsonify(response_data)


@app.route("/patient_data", methods=["POST"])
def get_patient_data():
    req_uid = str(uuid.uuid4()) 
    start_time_total = time.time()
    client_ip = get_client_ip(request)  
    conv_hist=None

    # Retrieve JSON payload
    data = request.get_json()
    if not data:
        log_error(f"UID {req_uid}: No JSON payload provided")
        return make_response(jsonify({"error": "No JSON payload provided"}), 400)

    patient_account = data.get("patient_account", None)
    doctors_query = data.get("doctors_query", None)
    ehr_user_id = data.get("ehr_user_id", None)

    log_info(f"UID {req_uid}: Received /patient_data request from {client_ip}.")
    update_patient_data_metric(client_ip)

    if doctors_query is None:
        log_error(f"UID {req_uid}: 'doctors_query' is missing in the payload")
        return make_response(jsonify({"error": "doctors_query missing in payload"}), 400)
    
    if patient_account is None:
        log_error(f"UID {req_uid}: 'patient account' is missing in the payload")
        return make_response(jsonify({"error": "patient account missing in payload"}), 400)
    
    if ehr_user_id is None:
        log_error(f"UID {req_uid}: 'ehr_user_id account' is missing in the payload")
        return make_response(jsonify({"error": "ehr_user_id missing in payload"}), 400)
    
    if ehr_user_id:
        conv_hist = Database.execute_conversation_query(ehr_user_id, "patient_data")
    try:
        query_category = classify_query(doctors_query)
        log_info(f"UID {req_uid}: Classified query as '{query_category}'.")
    except Exception as e:
        log_error(f"UID {req_uid}: Error classifying query: {e}")
        return make_response(jsonify({"error": "Error classifying query"}), 500)

    try:
        start_time = time.time()
        cached_data, is_cache = fetch_patient_data_with_cache(patient_account)
        if is_cache:
            end_time = time.time()
            log_info(f"UID {req_uid}: Data cached: {cached_data}.")
            log_info(f"UID {req_uid}: Data was cached. Time to read from cache: {end_time - start_time}.")
        else:
            end_time = time.time()
            log_info(f"UID {req_uid}: Data was not cached. Time to read from database: {end_time - start_time}.")
            cache_fallback_patient_data(cached_data)
            log_info(f"UID {req_uid}: Cached fallback patient data for future use.")
            if ehr_user_id:
                cache_user_patient_association(ehr_user_id, patient_account)

        if query_category == "medical":
            relevant_data = cached_data["medical"]
            chatbot_prompt = Medi_chatbot_prompt(medical_history=relevant_data, doctors_query=doctors_query, chat_history=conv_hist)
        elif query_category == "non_medical":
            relevant_data = cached_data["non_medical"]
            chatbot_prompt = Non_Medi_chatbot_prompt(non_medical_history=relevant_data, doctors_query=doctors_query, chat_history=conv_hist)
        elif query_category == "hybrid":
            chatbot_prompt = Hybrid_chatbot_prompt(
                medical_history=cached_data["medical"],
                non_medical_history=cached_data["non_medical"],
                doctors_query=doctors_query,
                chat_history=conv_hist
            )
        else:
            log_error(f"UID {req_uid}: Query classification returned unexpected type: {query_category}")
            return make_response(jsonify({"error": "Unexpected query type"}), 400)

    except Exception as e:
        log_error(f"UID {req_uid}: Error fetching patient data: {e}")
        return make_response(jsonify({"error": "Error fetching patient data. Please send correct request."}), 500)

    try:
        start_time = time.time()
        response_data = generate_response(chatbot_prompt)
        end_time = time.time()
        log_info(f"UID {req_uid}: Generating response from gemini. Time: {end_time - start_time}.")
    except Exception as e:
        log_error(f"UID {req_uid}: Error generating response, please try again later: {e}")
        return make_response(jsonify({"error": "Error generating response, please try again later."}), 500)

    processing_time = time.time() - start_time_total
    log_info(f"UID {req_uid}: Processed /patient_data request from {client_ip} in total: {processing_time:.2f} seconds. Response: {response_data}")

    conversation_text=str({"user_query":doctors_query,"AI_response":response_data})
    Database.insert_chatbot_log(conversation_text,ehr_user_id,"patient_data",patient_account)
    print("DATA DUMPTED")
    return jsonify(response_data)














@app.route("/patient_data_phr", methods=["POST"])
def get_patient_data_phr():
    req_uid = str(uuid.uuid4()) 
    start_time_total = time.time()
    client_ip = get_client_ip(request)  
    conv_hist=None

    # Authentication check - Verify API key in headers
    expected_api_key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJodHRwOi8vc2NoZW1hcy54bWxzb2FwLm9yZy93cy8yMDA1LzA1L2lkZW50aXR5L2NsYWltcy9uYW1laWRlbnRpZmllciI6ImdXTUJRR0NRZGpYN0Q0VlNJVy85Mmc9PSIsImh0dHA6Ly9zY2hlbWFzLnhtbHNvYXAub3JnL3dzLzIwMDUvMDUvaWRlbnRpdHkvY2xhaW"
    
    # Get API key from request headers
    provided_api_key = request.headers.get('api-Key')
    
    if not provided_api_key:
        log_error(f"UID {req_uid}: Missin key in request headers from {client_ip}")
        return make_response(jsonify({
            "status": False,
            "response": "Authentication failed"
        }), 401)
    
    if provided_api_key != expected_api_key:
        log_error(f"UID {req_uid}: Invalid  key provided from {client_ip}")
        return make_response(jsonify({
            "status": False,
            "response": "Authentication failed: Invalid  key"
        }), 401)
    
    log_info(f"UID {req_uid}: API key authentication successful from {client_ip}")

    # Retrieve JSON payload
    data = request.get_json()
    if not data:
        log_error(f"UID {req_uid}: No JSON payload provided")
        return make_response(jsonify({
            "status": False,
            "response": "No JSON payload provided"
        }), 400)

    patient_account = data.get("patient_account", None)
    user_query = data.get("user_query", None)


    log_info(f"UID {req_uid}: Received /patient_data request from {client_ip}.")
    update_patient_data_metric(client_ip)

    if user_query is None:
        log_error(f"UID {req_uid}: 'user_query' is missing in the payload")
        return make_response(jsonify({
            "status": False,
            "response": "user_query missing in payload"
        }), 400)
    

    if patient_account is None:
        log_error(f"UID {req_uid}: 'patient_account' is missing in the payload")
        return make_response(jsonify({
            "status": False,
            "response": "patient_account missing in payload"
        }), 400)

    if patient_account:
        conv_hist = Database.execute_conversation_query(patient_account, "patient_data_phr")

    try:
        query_category = classify_query(user_query)
        log_info(f"UID {req_uid}: Classified query as '{query_category}'.")
    except Exception as e:
        log_error(f"UID {req_uid}: Error classifying query: {e}")
        return make_response(jsonify({
            "status": False,
            "response": "Error classifying query"
        }), 500)

    try:
        
        start_time = time.time()
        cached_data, is_cache = fetch_patient_data_with_cache(patient_account)
        if is_cache:
            end_time = time.time()
            log_info(f"UID {req_uid}: Data was cached. Time to read from cache: {end_time - start_time}.")
        else:
            end_time = time.time()
            log_info(f"UID {req_uid}: Data was not cached. Time to read from database: {end_time - start_time}.")
            
            # Cache the data for fallback use and user association
            cache_fallback_patient_data(cached_data)
            if patient_account:
                cache_user_patient_association(patient_account, patient_account)

        if query_category == "medical":
            relevant_data = cached_data["medical"]
            chatbot_prompt = Medi_chatbot_prompt_phr(medical_history=relevant_data, user_query=user_query, chat_history=conv_hist)
            # log_info(f"UID {req_uid}: Created medical chatbot prompt with patient data.{chatbot_prompt}")
        elif query_category == "non_medical":
            relevant_data = cached_data["non_medical"]
            chatbot_prompt = Non_Medi_chatbot_prompt_phr(non_medical_history=relevant_data, user_query=user_query, chat_history=conv_hist)
        elif query_category == "hybrid":
            chatbot_prompt = Hybrid_chatbot_prompt_phr(
                medical_history=cached_data["medical"],
                non_medical_history=cached_data["non_medical"],
                user_query=user_query,
                chat_history=conv_hist
            )
        else:
            log_error(f"UID {req_uid}: Query classification returned unexpected type: {query_category}")
            return make_response(jsonify({"error": "Unexpected query type"}), 400)

    except Exception as e:
        log_error(f"UID {req_uid}: Error fetching patient data: {e}")
        return make_response(jsonify({"error": "Error fetching patient data from database. Please send correct request."}), 500)

    # Generate response from the LLM based on the chosen prompt.
    try:
        start_time = time.time()
        response_data = generate_response(chatbot_prompt)
        end_time = time.time()
        log_info(f"UID {req_uid}: Generating response from gemini. Time: {end_time - start_time}.")
    except Exception as e:
        log_error(f"UID {req_uid}: Error generating response, please try again later: {e}")
        return make_response(jsonify({"error": "Error generating response, please try again later."}), 500)

    processing_time = time.time() - start_time_total
    log_info(f"UID {req_uid}: Processed /patient_data_phr request from {client_ip} in total: {processing_time:.2f} seconds. Response: {response_data}")

    conversation_text=str({"user_query":user_query,"AI_response":response_data})
    Database.insert_chatbot_log(conversation_text,patient_account,"patient_data_phr",patient_account)
    print("DATA DUMPTED")
    
    # Return response in the specified JSON format
    return jsonify({
        "status": True,
        "response": response_data
    })














@app.route("/transcribe", methods=["POST"])
def transcribe_endpoint():
    req_uid = str(uuid.uuid4())  # Unique identifier for this request.
    start_time = time.time()
    client_ip = get_client_ip(request)

    # Check if the file part is present in the request.
    if 'audio' not in request.files:
        log_error(f"UID {req_uid}: No audio file provided in /transcribe")
        return make_response(jsonify({"error": "No audio file provided"}), 400)

    audio = request.files['audio']
    log_info(f"UID {req_uid}: Received /transcribe request from {client_ip} with file: {audio.filename}")

    if audio.filename == "":
        log_error(f"UID {req_uid}: No selected file in /transcribe")
        return make_response(jsonify({"error": "No selected file"}), 400)

    if not allowed_file(audio.filename):
        log_error(f"UID {req_uid}: File extension not allowed in /transcribe: {audio.filename}")
        allowed_extensions = "wav, mp3, ogg, webm, flac"
        return make_response(jsonify({"error": f"File extension not allowed. Allowed extensions are: {allowed_extensions}"}), 400)

    file_format = audio.filename.rsplit('.', 1)[1].lower()
    try:
        # Save the uploaded audio to a temporary file.
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{file_format}") as tmp:
            content = audio.read()
            tmp.write(content)
            temp_audio_path = tmp.name
        print(f"Saved temporary file at: {temp_audio_path}")
        log_info(f"UID {req_uid}: Saved temporary file at: {temp_audio_path} from {client_ip}")
    except Exception as e:
        log_error(f"UID {req_uid}: Error saving temporary file in /transcribe: {e}")
        return make_response(jsonify({"error": "Error saving temporary file."}), 500)

    update_transcribe_metric(client_ip)
    try:
        transcript = transcribe_audio(temp_audio_path, file_format=file_format)
    except Exception as e:
        log_error(f"UID {req_uid}: Error during transcription in /transcribe: {e}")
        return make_response(jsonify({"error": "Error in generating transcript."}), 500)
    finally:
        try:
            os.remove(temp_audio_path)
            print(f"Deleted temporary file: {temp_audio_path}")
            log_info(f"UID {req_uid}: Deleted temporary file: {temp_audio_path}")
        except Exception as e:
            log_error(f"UID {req_uid}: Error deleting temporary file: {e}")
            print(f"Error deleting temporary file: {e}")

    processing_time = time.time() - start_time
    log_info(f"UID {req_uid}: Processed /transcribe request from {client_ip} in {processing_time:.2f} seconds. Transcript: {transcript}")

    # Return the transcript as JSON.
    return transcript


@app.route("/fetch_logfile_names", methods=["GET"])
def fetch_logfile_names():
    log_folder = "log_folder"
    try:
        files = os.listdir(log_folder)
        log_info("Fetched logfile names.")
        return jsonify({"log_files": files})
    except Exception as e:
        log_error(f"Error fetching logfile names: {e}")
        return make_response(jsonify({"error": f"Error fetching logfile names: {e}"}), 500)


@app.route("/fetch_logfile", methods=["POST"])
def fetch_logfile():
    data = request.get_json()
    if not data or "filename" not in data:
        return make_response(jsonify({"error": "Filename not provided"}), 400)
    filename = data["filename"]
    log_folder = "log_folder"
    file_path = os.path.join(log_folder, filename)
    if not os.path.exists(file_path):
        log_error(f"Log file {filename} not found.")
        return make_response(jsonify({"error": "Log file not found"}), 404)
    try:
        log_info(f"Fetched logfile {filename}.")
        # Use send_file to return the log file.
        return send_file(file_path, mimetype="text/plain", as_attachment=True, download_name=filename)
    except Exception as e:
        log_error(f"Error fetching logfile {filename}: {e}")
        return make_response(jsonify({"error": f"Error fetching logfile: {e}"}), 500)
    
    
@app.route("/medical_assistant", methods=["POST"])
def get_answer():
    req_uid = str(uuid.uuid4()) 
    start_time_total = time.time()
    client_ip = get_client_ip(request)  
    conv_hist=None

    data = request.get_json()
    if not data:
        log_error(f"UID {req_uid}: No JSON payload provided")
        return make_response(jsonify({"error": "No JSON payload provided"}), 400)

    doctors_query = data.get("doctors_query", None)
    specialty = data.get("speciality", None)
    ehr_user_id = data.get("ehr_user_id", None)

    log_info(f"UID {req_uid}: Received /patient_data request from {client_ip}.")
    update_patient_data_metric(client_ip)

    if doctors_query is None:
        log_error(f"UID {req_uid}: 'doctors_query' is missing in the payload")
        return make_response(jsonify({"error": "doctors_query missing in payload"}), 400)
    
    if specialty is None:
        log_error(f"UID {req_uid}: 'specialty' is missing in the payload")
        return make_response(jsonify({"error": "specialty missing in payload"}), 400)
    
    if ehr_user_id is None:
        log_error(f"UID {req_uid}: 'ehr_user_id' is missing in the payload")
        # return make_response(jsonify({"error": "ehr_user_id missing in payload"}), 400)
    if ehr_user_id:
        conv_hist=Database.execute_conversation_query(ehr_user_id,"medical_assistant")
    try:
        start_time = time.time()
        chat_prompt = assistant_prompt(doctors_query,specialty,conv_hist)
        
    except Exception as e:
        log_error(f"UID {req_uid}: Error fetching patient data: {e}")
        return make_response(jsonify({"error": "Error fetching patient data from database. Please send correct request."}), 500)

    try:
        start_time = time.time()
        response_data = generate_response(chat_prompt)
        end_time = time.time()
        log_info(f"UID {req_uid}: Generating response from gemini. Time: {end_time - start_time}.")
    except Exception as e:
        log_error(f"UID {req_uid}: Error generating response, please try again later: {e}")
        return make_response(jsonify({"error": "Error generating response, please try again later."}), 500)

    processing_time = time.time() - start_time_total
    log_info(f"UID {req_uid}: Processed /patient_data request from {client_ip} in total: {processing_time:.2f} seconds. Response: {response_data}")
    conversation_text=str({"user_query":doctors_query,"AI_response":response_data})
    Database.insert_chatbot_log(conversation_text,ehr_user_id,"medical_assistant")
    return jsonify(response_data)


@app.route("/general_assistant", methods=["POST"])
def get_general_answer():
    req_uid = str(uuid.uuid4()) 
    start_time_total = time.time()
    client_ip = get_client_ip(request)  
    
  
    data = request.get_json()
    query = data.get("query", None)
    ehr_user_id = data.get("ehr_user_id", None)
    conv_hist=None
    
    if not data:
        log_error(f"UID {req_uid}: No JSON payload provided")
        return make_response(jsonify({"error": "No JSON payload provided"}), 400)

    if query is None:
        log_error(f"UID {req_uid}: 'query' is missing in the payload")
        return make_response(jsonify({"error": "Query missing in payload"}), 400)
    
    if ehr_user_id is None:
        log_error(f"UID {req_uid}: 'ehr_user_id' is missing in the payload")
        # return make_response(jsonify({"error": "ehr_user_id missing in payload"}), 400)
    if ehr_user_id:
        conv_hist=Database.execute_conversation_query(ehr_user_id,"general_assistant")
    try:
        start_time = time.time()
        chat_prompt = general_prompt(query,conv_hist)
    except Exception as e:
        log_error(f"UID {req_uid}: Error in generating response: {e}")
        return make_response(jsonify({"error": "Something went wrong."}), 500)
    try:
        start_time = time.time()
        response_data = generate_response_v2(chat_prompt)
        end_time = time.time()
        log_info(f"UID {req_uid}: Generating response from gemini. Time: {end_time - start_time}.")
    except Exception as e:
        log_error(f"UID {req_uid}: Error generating response, please try again later: {e}")
        return make_response(jsonify({"error": "Error generating response, please try again later."}), 500)

    processing_time = time.time() - start_time_total
    log_info(f"UID {req_uid}: Processed /general_assistant request from {client_ip} in total: {processing_time:.2f} seconds. Response: {response_data}")
    conversation_text=str({"user_query":query,"AI_response":response_data})
    Database.insert_chatbot_log(conversation_text,ehr_user_id,"general_assistant")
    return jsonify(response_data)


@app.route("/redis-health", methods=["GET"])
def redis_health_check():
    """Check Redis connection status and return health information"""
    req_uid = str(uuid.uuid4())
    client_ip = get_client_ip(request)
    
    log_info(f"UID {req_uid}: Redis health check requested from {client_ip}")
    
    try:
        # Test Redis connection
        connection_status = test_redis_connection()
        
        if connection_status:
            # Get cache statistics if connection is successful
            cache_stats = get_cache_stats()
            
            response_data = {
                "status": "healthy",
                "redis_connection": "connected",
                "cache_stats": cache_stats,
                "timestamp": time.time()
            }
            log_info(f"UID {req_uid}: Redis health check successful")
            return jsonify(response_data), 200
        else:
            response_data = {
                "status": "unhealthy",
                "redis_connection": "failed",
                "error": "Could not connect to Redis server",
                "timestamp": time.time()
            }
            log_error(f"UID {req_uid}: Redis health check failed - connection error")
            return jsonify(response_data), 503
            
    except Exception as e:
        response_data = {
            "status": "error",
            "redis_connection": "error",
            "error": str(e),
            "timestamp": time.time()
        }
        log_error(f"UID {req_uid}: Redis health check error: {str(e)}")
        return jsonify(response_data), 500


@app.route("/cache-info", methods=["GET"])
def cache_info():
    """Get detailed cache information and statistics"""
    req_uid = str(uuid.uuid4())
    client_ip = get_client_ip(request)
    
    log_info(f"UID {req_uid}: Cache info requested from {client_ip}")
    
    try:
        from data_cache import get_cache_stats, clear_cache_by_pattern
        
        cache_stats = get_cache_stats()
        
        # Get pattern-based cache counts
        patient_keys_count = len(redis_client.keys("patient:*"))
        cch_keys_count = len(redis_client.keys("cch:*"))
        user_keys_count = len(redis_client.keys("user:*"))
        fallback_keys_count = len(redis_client.keys("fallback:*"))
        
        response_data = {
            "cache_statistics": cache_stats,
            "cache_key_counts": {
                "patient_specific": patient_keys_count,
                "cch_data": cch_keys_count,
                "user_associations": user_keys_count,
                "fallback_data": fallback_keys_count
            },
            "cache_ttl_settings": {
                "patient_data": f"{CACHE_TTL} seconds ({CACHE_TTL//60} minutes)",
                "cch_data": f"{CACHE_TTL_CCH} seconds ({CACHE_TTL_CCH//60} minutes)",
                "fallback_data": f"{CACHE_TTL_FALLBACK} seconds ({CACHE_TTL_FALLBACK//60} minutes)"
            },
            "timestamp": time.time()
        }
        
        log_info(f"UID {req_uid}: Cache info retrieved successfully")
        return jsonify(response_data), 200
        
    except Exception as e:
        log_error(f"UID {req_uid}: Error retrieving cache info: {str(e)}")
        return jsonify({
            "error": "Error retrieving cache information",
            "details": str(e),
            "timestamp": time.time()
        }), 500


os.environ['TZ'] = 'UTC'

# Scheduler to log daily stats at 23:30.
# scheduler = BackgroundScheduler(timezone=pytz.utc)

def scheduled_job():
    log_daily_stats()

# Schedule the job at 23:30 every day.
# scheduler.add_job(scheduled_job, 'cron', hour=23, minute=30)
# scheduler.start()

# # Ensure the scheduler shuts down when the app exits.
# atexit.register(lambda: scheduler.shutdown())

# Run the Flask app
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=4029)
