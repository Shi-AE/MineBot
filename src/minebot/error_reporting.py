import traceback


def format_exception(error: BaseException) -> str:
    """格式化异常及其完整调用栈，供错误日志和跨线程信号传递。"""
    return "".join(traceback.format_exception(error)).rstrip()
