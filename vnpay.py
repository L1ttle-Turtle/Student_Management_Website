import hashlib
import hmac
import urllib.parse
from datetime import datetime

class Vnpay:
    def __init__(self):
        self.inputData = {}

    def add_param(self, key, value):
        if value:
            self.inputData[key] = value

    def get_payment_url(self, base_url, secret_key):
        sorted_keys = sorted(self.inputData.keys())
        query = "&".join([f"{key}={urllib.parse.quote(str(self.inputData[key]))}" for key in sorted_keys])
        hash_data = "&".join([f"{key}={self.inputData[key]}" for key in sorted_keys])
        secure_hash = hmac.new(secret_key.encode(), hash_data.encode(), hashlib.sha512).hexdigest()
        return f"{base_url}?{query}&vnp_SecureHash={secure_hash}"

    def validate_return(self, secret_key):
        vnp_SecureHash = self.inputData.pop('vnp_SecureHash', None)
        vnp_SecureHashType = self.inputData.pop('vnp_SecureHashType', None)
        sorted_keys = sorted(self.inputData.keys())
        hash_data = "&".join([f"{key}={self.inputData[key]}" for key in sorted_keys])
        secure_hash = hmac.new(secret_key.encode(), hash_data.encode(), hashlib.sha512).hexdigest()
        return secure_hash == vnp_SecureHash
