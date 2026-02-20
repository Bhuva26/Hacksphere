"""
Utilities package for Legal Metrology Compliance Checker
"""

from .logger import get_logger
from .user_agents import get_random_user_agent

__all__ = ['get_logger', 'get_random_user_agent']
