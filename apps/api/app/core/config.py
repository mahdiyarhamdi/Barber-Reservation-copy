from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
import os


def read_secret_file(file_path: str, default: str = "") -> str:
    """Read secret from file if it exists, otherwise return default."""
    if os.path.exists(file_path):
        with open(file_path, 'r') as f:
            return f.read().strip()
    return default


class Settings(BaseSettings):
    # Application
    project_name: str = Field(default="Barber Reservation API")
    version: str = Field(default="0.1.0")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    
    # Database
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_user: str = Field(default="app")
    postgres_password: str = Field(default="changeme123")
    postgres_password_file: Optional[str] = Field(default=None)
    postgres_db: str = Field(default="barber_reservation")
    
    # Security
    secret_key: str = Field(default="your-secret-key-here")
    secret_key_file: Optional[str] = Field(default=None)
    
    # CORS
    cors_origins: list[str] = Field(default=["http://localhost:3000"])
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # Read secrets from files if specified
        if self.postgres_password_file:
            self.postgres_password = read_secret_file(
                self.postgres_password_file, 
                self.postgres_password
            )
        
        if self.secret_key_file:
            self.secret_key = read_secret_file(
                self.secret_key_file, 
                self.secret_key
            )
    
    @property
    def database_url(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
    
    class Config:
        env_file = ".env"


settings = Settings()
