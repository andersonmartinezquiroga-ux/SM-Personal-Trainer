"""Regression: only the exact reviewed YPAI radio group is accepted."""
import copy
import unittest
from unittest.mock import patch
import workflow_engine as workflow

URL = "https://freelancer.ypai.ai/jobs/openings/conversation-video-spanish-co"

def field(name, kind="text", label="", required=True):
    return dict(name=name,type=kind,label=label,required=required,identity="name",
                visible=True,enabled=True,custom_choice=False)

class RadioMetadataTests(unittest.TestCase):
    def setUp(self):
        metadata = [field("name"),field("email","email"),
            field("l1","radio","Yes, Spanish is my first language"),
            field("l1","radio","No, Spanish is not my first language"),
            field("consent","checkbox"),field("cv","file",required=False)]
        self.public = dict(submitted=False, fields=metadata,
            required_fields=[{k:v for k,v in x.items() if k!="required"}
                             for x in metadata if x["required"]],
            unidentified_required_count=0, application_form_visible=True,
            listing_visible=True, consent_or_captcha_present=True,
            adapter_summary={"required_approval_scopes":["terms_or_privacy"]})
    def run_workflow(self,url=URL):
        with patch.object(workflow,"checked_url"), patch.object(workflow,"inspect",return_value=copy.deepcopy(self.public)):
            result=workflow.prepare_workflow(url)
        self.assertIs(result["submitted"],False)
        self.assertIs(result["external_submission"],False)
        self.assertIs(result["full_form_readiness"]["full_form_verified"],False)
        return result
    def test_expected_group(self):
        result=self.run_workflow()
        self.assertTrue(result["full_form_readiness"]["metadata_complete"])
        self.assertEqual(result["full_form_readiness"]["required_field_names_missing"],["consent","email","l1","name"])
        self.assertEqual(result["next_action"],"prepare_required_fields_for_owner_review")
        self.assertEqual(result["workflow_stage"],"owner_authorization_required")
    def test_other_url(self):
        self.assertFalse(self.run_workflow(URL+"?changed=1")["full_form_readiness"]["metadata_complete"])
    def test_duplicate_text(self):
        self.public["fields"].append(field("name"))
        self.assertFalse(self.run_workflow()["full_form_readiness"]["metadata_complete"])
    def test_changed_radio_label(self):
        self.public["fields"][2]["label"]="Other"
        self.assertFalse(self.run_workflow()["full_form_readiness"]["metadata_complete"])
    def test_truncated_radio_summary(self):
        self.public["required_fields"].pop(2)
        self.assertFalse(self.run_workflow()["full_form_readiness"]["metadata_complete"])
    def test_disabled_radio(self):
        self.public["fields"][2]["enabled"]=False
        self.assertFalse(self.run_workflow()["full_form_readiness"]["metadata_complete"])
    def test_unknown_required_field(self):
        self.public["unidentified_required_count"]=1
        self.assertFalse(self.run_workflow()["full_form_readiness"]["metadata_complete"])
    def test_consent_cannot_be_filled(self):
        with self.assertRaises(ValueError):
            workflow._safe_fields({"consent":"true"})

if __name__=="__main__":
    unittest.main()
