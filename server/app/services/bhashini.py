"""BHASHINI ULCA pipeline: ASR, TTS and translation.

Follows the public ULCA two-step flow (getModelsPipeline, then compute on the returned callback URL).
NOT YET VERIFIED against a live key: workstream C verifies it on day 1 (see docs/CHECKLIST.md).
"""
from __future__ import annotations

import base64

import httpx

PIPELINE_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"


class BhashiniError(RuntimeError):
    pass


class BhashiniClient:
    name = "bhashini"

    def __init__(self, user_id: str, api_key: str, pipeline_id: str, timeout: float = 60.0) -> None:
        self._user_id = user_id
        self._api_key = api_key
        self._pipeline_id = pipeline_id
        self._timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self._user_id and self._api_key)

    def _pipeline(self, task: dict) -> tuple[str, dict, str]:
        if not self.configured:
            raise BhashiniError("BHASHINI is not configured")
        try:
            response = httpx.post(
                PIPELINE_URL,
                headers={"userID": self._user_id, "ulcaApiKey": self._api_key},
                json={"pipelineTasks": [task], "pipelineRequestConfig": {"pipelineId": self._pipeline_id}},
                timeout=self._timeout,
            )
            response.raise_for_status()
            data = response.json()
            endpoint = data["pipelineInferenceAPIEndPoint"]
            service_id = data["pipelineResponseConfig"][0]["config"][0]["serviceId"]
            header = {endpoint["inferenceApiKey"]["name"]: endpoint["inferenceApiKey"]["value"]}
            return endpoint["callbackUrl"], header, service_id
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise BhashiniError(f"BHASHINI pipeline lookup failed: {exc}") from exc

    def _compute(self, url: str, header: dict, body: dict) -> dict:
        try:
            response = httpx.post(url, headers=header, json=body, timeout=self._timeout)
            response.raise_for_status()
            return response.json()["pipelineResponse"][0]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise BhashiniError(f"BHASHINI compute failed: {exc}") from exc

    def transcribe(self, audio: bytes, filename: str, lang: str) -> str:
        audio_format = (filename.rsplit(".", 1)[-1] if "." in filename else "wav").lower()
        task = {"taskType": "asr", "config": {"language": {"sourceLanguage": lang}}}
        url, header, service_id = self._pipeline(task)
        body = {
            "pipelineTasks": [{
                "taskType": "asr",
                "config": {"language": {"sourceLanguage": lang}, "serviceId": service_id,
                           "audioFormat": audio_format, "samplingRate": 16000},
            }],
            "inputData": {"audio": [{"audioContent": base64.b64encode(audio).decode()}]},
        }
        try:
            return self._compute(url, header, body)["output"][0]["source"]
        except (KeyError, IndexError) as exc:
            raise BhashiniError(f"unexpected BHASHINI ASR response: {exc}") from exc

    def synthesize(self, text: str, lang: str, gender: str = "female") -> bytes:
        task = {"taskType": "tts", "config": {"language": {"sourceLanguage": lang}}}
        url, header, service_id = self._pipeline(task)
        body = {
            "pipelineTasks": [{"taskType": "tts", "config": {"language": {"sourceLanguage": lang},
                                                             "serviceId": service_id, "gender": gender}}],
            "inputData": {"input": [{"source": text}]},
        }
        try:
            return base64.b64decode(self._compute(url, header, body)["audio"][0]["audioContent"])
        except (KeyError, IndexError, ValueError) as exc:
            raise BhashiniError(f"unexpected BHASHINI TTS response: {exc}") from exc

    def translate(self, text: str, source: str, target: str) -> str:
        lang = {"sourceLanguage": source, "targetLanguage": target}
        url, header, service_id = self._pipeline({"taskType": "translation", "config": {"language": lang}})
        body = {
            "pipelineTasks": [{"taskType": "translation", "config": {"language": lang, "serviceId": service_id}}],
            "inputData": {"input": [{"source": text}]},
        }
        try:
            return self._compute(url, header, body)["output"][0]["target"]
        except (KeyError, IndexError) as exc:
            raise BhashiniError(f"unexpected BHASHINI translation response: {exc}") from exc
