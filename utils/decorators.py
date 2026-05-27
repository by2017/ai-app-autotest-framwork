"""通用装饰器 - 常用的测试辅助装饰器"""

import time
import functools
from loguru import logger


def retry(max_attempts: int = 3, delay: float = 1.0, backoff: float = 2.0, exceptions=(Exception,)):
    """
    重试装饰器 - 支持指数退避

    用法:
        @retry(max_attempts=3, delay=1)
        def flaky_operation():
            ...
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            current_delay = delay
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_attempts:
                        logger.warning(
                            f"{func.__name__} 失败 (尝试 {attempt}/{max_attempts}): {e}, "
                            f"{current_delay}s后重试"
                        )
                        time.sleep(current_delay)
                        current_delay *= backoff
                    else:
                        logger.error(f"{func.__name__} 最终失败: {e}")
            raise last_exception
        return wrapper
    return decorator


def timer(func):
    """计时装饰器"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        logger.info(f"{func.__name__} 耗时: {elapsed:.2f}s")
        return result
    return wrapper


def log_action(action: str):
    """操作日志装饰器"""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            logger.info(f"[操作] {action}")
            try:
                result = func(*args, **kwargs)
                logger.info(f"[完成] {action}")
                return result
            except Exception as e:
                logger.error(f"[失败] {action}: {e}")
                raise
        return wrapper
    return decorator
