import os
import io
import tempfile
from google.cloud import speech
from pydub import AudioSegment

# Suppress ALSA warnings
os.environ['PYTHONWARNINGS'] = 'ignore:ALSA'

os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = "config/aiml-365220-b6aec5dba4a2.json"

# Initialize the Google Speech Client
client = speech.SpeechClient()

# Allowed audio extensions
ALLOWED_EXTENSIONS = {"wav", "mp3", "ogg", "webm", "flac"}

def allowed_file(filename):
    """Check if the file has an allowed extension."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# -------------------------------------------------------------------
# Function: Transcribe Audio (with Resampling and 16-bit conversion)
# -------------------------------------------------------------------
def transcribe_audio(audio_file_path, file_format='wav'):
    """
    Reads the given audio file, resamples it to 16000 Hz, forces it to use 16-bit samples,
    and sends it to Google Speech-to-Text API for transcription.
    
    The file_format parameter should match the actual format of the uploaded file.
    """
    print("==== TRANSCRIBE AUDIO START ====")
    print(f"Received audio file path: {audio_file_path}")

    try:
        with open(audio_file_path, "rb") as af:
            original_audio = af.read()
        print(f"Audio file read successfully, size: {len(original_audio)} bytes")
    except Exception as e:
        err = f"Error reading audio file: {e}"
        print(err)
        return err

    try:
        # Load the audio file with the proper file format
        audio_segment = AudioSegment.from_file(io.BytesIO(original_audio), format=file_format)
        print(f"Original frame rate: {audio_segment.frame_rate}")
        
        # Force conversion to 16-bit samples (2 bytes per sample)
        audio_segment = audio_segment.set_sample_width(2)
        
        # Resample to 16000 Hz
        resampled_audio = audio_segment.set_frame_rate(16000)
        resampled_io = io.BytesIO()
        # Export as wav (LINEAR16)
        resampled_audio.export(resampled_io, format="wav")
        resampled_audio_bytes = resampled_io.getvalue()
        print(f"Resampled audio size: {len(resampled_audio_bytes)} bytes")
    except Exception as e:
        err = f"Error resampling audio: {e}"
        print(err)
        return err

    debug_audio_path = "temp_audio.wav"
    try:
        with open(debug_audio_path, "wb") as wf:
            wf.write(resampled_audio_bytes)
        print(f"Resampled audio saved for debugging as '{debug_audio_path}'")
    except Exception as e:
        print(f"Error saving debug audio file: {e}")

    try:
        recognition_config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=16000,
            language_code="en-US"
        )
        audio = speech.RecognitionAudio(content=resampled_audio_bytes)
        print("Sending resampled audio content to Google Speech-to-Text API...")
        response = client.recognize(config=recognition_config, audio=audio)
        print("Received response from Google Speech-to-Text API")
    except Exception as e:
        err = f"Error during speech recognition: {e}"
        print(err)
        return err

    transcription = ""
    for result in response.results:
        alternative = result.alternatives[0]
        transcription += alternative.transcript + " "
        print(f"Transcript segment: {alternative.transcript}")

    transcription = transcription.strip()
    if not transcription:
        print("No speech detected in the audio.")
        return "No speech detected."

    print(f"Final transcription: {transcription}")
    print("==== TRANSCRIBE AUDIO END ====")
    return transcription