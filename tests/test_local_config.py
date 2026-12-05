import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_config import load_local_env


class LocalConfigTests(unittest.TestCase):
    def test_load_quotes_literal_and_environment_priority(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'AI_MODEL':'existing'}, clear=True):
            p=Path(tmp)/'.env'
            p.write_text('# private\nAI_MODEL=file-model\nAI_API_KEY="test-secret"\nLITERAL=$(never-run)\n')
            load_local_env(p)
            self.assertEqual(os.environ['AI_MODEL'],'existing')
            self.assertEqual(os.environ['AI_API_KEY'],'test-secret')
            self.assertEqual(os.environ['LITERAL'],'$(never-run)')

    def test_production_and_opt_out_do_not_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'.env';p.write_text('AI_API_KEY=test-secret\n')
            for env in [{'APP_ENV':'production'},{'RENDER':'true'},{'POLICY_ASSIST_LOAD_ENV':'0'}]:
                with patch.dict(os.environ,env,clear=True):
                    load_local_env(p)
                    self.assertNotIn('AI_API_KEY',os.environ)

    def test_invalid_input_does_not_leak_or_partially_load(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{},clear=True):
            p=Path(tmp)/'.env';p.write_text('AI_MODEL=qwen-flash\nAI_API_KEY="private-value\n')
            with self.assertRaises(ValueError) as caught:
                load_local_env(p)
            self.assertNotIn('private-value',str(caught.exception))
            self.assertNotIn('AI_MODEL',os.environ)
