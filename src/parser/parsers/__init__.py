from src.parser.parsers.bazel_parser import BazelParser
from src.parser.parsers.kanto_parser import KantoParser
from src.parser.parsers.kuksa_parser import KuksaParser
from src.parser.parsers.docker_compose_parser import DockerComposeParser
from src.parser.parsers.systemd_parser import SystemdParser
from src.parser.parsers.module_bazel_parser import ModuleBazelParser
from src.parser.parsers.known_good_parser import KnownGoodParser
from src.parser.parsers.lifecycle_config_parser import LifecycleConfigParser
from src.parser.parsers.bazelrc_parser import BazelrcParser
from src.parser.parsers.mw_com_config_parser import MWComConfigParser

PARSERS = [
    BazelParser(),
    KantoParser(),
    KuksaParser(),
    DockerComposeParser(),
    SystemdParser(),
    ModuleBazelParser(),
    KnownGoodParser(),
    LifecycleConfigParser(),
    BazelrcParser(),
    MWComConfigParser(),
]


def parse_all(workspace_dir: str):
    from src.parser.models import ParseResult

    result = ParseResult()
    for parser_cls in PARSERS:
        try:
            parser_cls.parse(workspace_dir, result)
        except Exception as e:
            result.errors.append(f"{type(parser_cls).__name__}: {e}")
    return result
