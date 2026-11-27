"""Run the original regression and the replacement handover checks in one entry."""
import sys

import check_project
import replacement_check


def main():
    regression = check_project.main()
    replacement = replacement_check.main()
    return 0 if regression == 0 and replacement == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
