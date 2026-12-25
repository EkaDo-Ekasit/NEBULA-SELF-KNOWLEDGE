import unittest

from src.mintra_multi_network_telephony import MintraMultiNetworkTelephony


class Provider:
    def __init__(self, supports=True, result="remote-1", fail=False):
        self.supports = supports
        self.result = result
        self.fail = fail
        self.calls = []
    def supports_destination(self, *, destination):
        return self.supports
    def start_call(self, *, destination):
        self.calls.append(("start", destination))
        if self.fail:
            raise TimeoutError("ambiguous provider response")
        return self.result
    def end_call(self, *, call_id):
        self.calls.append(("end", call_id))
        return {"ended": True}


class MultiNetworkTelephonyTests(unittest.TestCase):
    def test_selects_first_configured_provider_that_supports_destination(self):
        a, b = Provider(False), Provider(True)
        router = MintraMultiNetworkTelephony([("carrier-a", a), ("sip-b", b)])
        call_id = router.start_call(destination="+66000000000")
        self.assertEqual(call_id, "sip-b:remote-1")
        self.assertEqual(a.calls, [])
        self.assertEqual(b.calls, [("start", "+66000000000")])

    def test_end_call_routes_to_original_provider(self):
        a, b = Provider(True), Provider(True)
        router = MintraMultiNetworkTelephony([("a", a), ("b", b)])
        call_id = router.start_call(destination="+66000000000")
        router.end_call(call_id=call_id)
        self.assertEqual(a.calls[-1], ("end", "remote-1"))
        self.assertEqual(b.calls, [])

    def test_no_supported_provider_does_not_place_call(self):
        a, b = Provider(False), Provider(False)
        router = MintraMultiNetworkTelephony([("a", a), ("b", b)])
        with self.assertRaises(LookupError):
            router.start_call(destination="+66000000000")
        self.assertEqual(a.calls + b.calls, [])

    def test_no_second_provider_attempt_after_ambiguous_provider_error(self):
        a, b = Provider(True, fail=True), Provider(True)
        router = MintraMultiNetworkTelephony([("a", a), ("b", b)])
        with self.assertRaises(TimeoutError):
            router.start_call(destination="+66000000000")
        self.assertEqual(len(a.calls), 1)
        self.assertEqual(b.calls, [])

    def test_duplicate_provider_ids_rejected(self):
        with self.assertRaises(ValueError):
            MintraMultiNetworkTelephony([("same", Provider()), ("same", Provider())])

    def test_invalid_provider_contract_rejected(self):
        with self.assertRaises(TypeError):
            MintraMultiNetworkTelephony([("bad", object())])

    def test_inspection_does_not_claim_live_coverage(self):
        router = MintraMultiNetworkTelephony([("a", Provider())])
        report = router.inspect()
        self.assertFalse(report["live_network_coverage_verified"])
        self.assertTrue(report["real_provider_adapters_required"])

    def test_destination_validation(self):
        router = MintraMultiNetworkTelephony([("a", Provider())])
        with self.assertRaises(ValueError):
            router.start_call(destination=" ")


if __name__ == "__main__":
    unittest.main()
