"""소유한 빈 사본에는 정적 파일만 수집하고 초기 월드를 중복 설치하지 않는다."""

from trial_snapshot import validate_request

if __name__ == "__main__":
    validate_request(True)
    import django
    from django.core.management import call_command

    django.setup()
    call_command("collectstatic", interactive=False, verbosity=0)
    validate_request(True)
