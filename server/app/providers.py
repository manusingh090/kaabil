"""External adapters, built once per app from Settings. Tests swap any field on app.state.providers."""
from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.services.asr_fallback import WhisperAsr
from app.services.asr_local import LocalWhisperAsr
from app.services.bhashini import BhashiniClient
from app.services.embeddings import Embedder, build_embedder
from app.services.llm import LLMClient, build_llm
from app.services.messaging import ConsoleSms, ExotelSms, SmsSender, TwilioSms, WhatsAppClient
from app.services.otp import DevOtp, OtpProvider, SupabaseOtp
from app.services.payments import (
    MockPayments,
    MockPayouts,
    PaymentProvider,
    PayoutProvider,
    RazorpayPayments,
    RazorpayXPayouts,
)
from app.services.speech import AsrProvider
from app.services.storage import LocalStorage, Storage, SupabaseStorage
from app.services.vc import CredentialSigner


@dataclass
class Providers:
    otp: OtpProvider
    llm: LLMClient | None
    embedder: Embedder
    asr: list[AsrProvider]
    bhashini: BhashiniClient
    storage: Storage
    payments: PaymentProvider
    payouts: PayoutProvider
    sms: SmsSender
    whatsapp: WhatsAppClient
    signer: CredentialSigner


def build_providers(s: Settings) -> Providers:
    bhashini = BhashiniClient(s.bhashini_user_id, s.bhashini_api_key, s.bhashini_pipeline_id)
    asr_by_name = {"local": LocalWhisperAsr(s.asr_model, s.asr_device),
                   "groq": WhisperAsr(s.groq_api_key, s.asr_fallback_model), "bhashini": bhashini}
    # The chosen provider first; the others stay as backups (skipped automatically when not configured).
    asr_chain = [asr_by_name[s.asr_provider]] + [p for name, p in asr_by_name.items() if name != s.asr_provider]

    if s.sms_provider == "twilio":
        sms: SmsSender = TwilioSms(s.sms_account_sid, s.sms_auth_token, s.sms_from)
    elif s.sms_provider == "exotel":
        sms = ExotelSms(s.sms_account_sid, s.sms_auth_token, s.sms_from)
    else:
        sms = ConsoleSms()

    return Providers(
        otp=SupabaseOtp(s.supabase_url, s.supabase_anon_key) if s.auth_provider == "supabase" else DevOtp(s.dev_otp_code),
        llm=build_llm(s.llm_provider, base_url=s.llm_base_url, model=s.llm_model, groq_api_key=s.groq_api_key),
        embedder=build_embedder(s.embedding_provider, s.embedding_model),
        asr=asr_chain,
        bhashini=bhashini,
        storage=(SupabaseStorage(s.supabase_url, s.supabase_service_role_key, s.storage_bucket)
                 if s.storage_provider == "supabase" else LocalStorage(s.storage_dir, s)),
        payments=(RazorpayPayments(s.razorpay_key_id, s.razorpay_key_secret, s.razorpay_webhook_secret)
                  if s.payment_provider == "razorpay" else MockPayments(s.razorpay_webhook_secret)),
        payouts=RazorpayXPayouts() if s.payout_provider == "razorpayx" else MockPayouts(),
        sms=sms,
        whatsapp=WhatsAppClient(s.whatsapp_token, s.whatsapp_phone_number_id, s.whatsapp_app_secret,
                                s.whatsapp_graph_version, allow_unsigned=s.env != "prod"),
        signer=CredentialSigner.from_settings(s.vc_signing_key_b64, s.jwt_secret, s.vc_issuer),
    )
