"""Offline regression tests for bounded Qwen generation; no network or model calls."""
import unittest
from unittest.mock import patch
import json
import qwen_kairos_native_proof as proof

EXPECTED={"order":["A","B","C"],"critical_minutes":20,"independent":"D","ready_for_submission":False}
def answer(result=EXPECTED, **updates):
    return {"model":proof.MODEL,"done":True,"eval_count":42,"response":json.dumps(result),**updates}

class BoundedQwenTests(unittest.TestCase):
    def test_small_json_budget_and_no_thinking(self):
        with patch.object(proof,"rpc",return_value=answer()) as rpc:
            self.assertEqual(proof.generate_result(),(EXPECTED,42))
            route,body=rpc.call_args.args
            self.assertEqual(route,"/api/generate")
            self.assertIs(body["think"],False)
            self.assertEqual(body["options"]["num_predict"],128)
            self.assertEqual(body["model"],proof.MODEL)
            self.assertEqual(rpc.call_count,1)

    def test_over_budget_is_not_success(self):
        with patch.object(proof,"rpc",return_value=answer(eval_count=129)):
            with self.assertRaisesRegex(RuntimeError,"model_execution_unverified"):
                proof.generate_result()

    def test_wrong_model_is_not_success(self):
        with patch.object(proof,"rpc",return_value=answer(model="wrong")):
            with self.assertRaisesRegex(RuntimeError,"model_execution_unverified"):
                proof.generate_result()

    def test_reject_numeric_false_and_float_minutes(self):
        for result in [{**EXPECTED,"ready_for_submission":0},{**EXPECTED,"critical_minutes":20.0}]:
            with patch.object(proof,"rpc",return_value=answer(result)):
                with self.assertRaisesRegex(RuntimeError,"reasoning_result_invalid"):
                    proof.generate_result()

    def test_timeout_does_not_retry_or_finish(self):
        with patch.object(proof,"rpc",side_effect=[{"models":[{"name":proof.MODEL,"digest":proof.DIGEST}]},TimeoutError("timeout")]) as rpc, patch.object(proof,"oidc",return_value="fake"), patch.object(proof,"proof",return_value={"task":proof.TASK}) as receipt:
            with self.assertRaises(TimeoutError):
                proof.main()
            self.assertEqual(rpc.call_count,2)
            receipt.assert_called_once_with("fake",{"action":"claim"},201)

    def test_unexpected_extra_fields_rejected(self):
        with patch.object(proof,"rpc",return_value=answer({**EXPECTED,"submitted":True})):
            with self.assertRaisesRegex(RuntimeError,"reasoning_result_invalid"):
                proof.generate_result()

if __name__=="__main__":
    unittest.main()
