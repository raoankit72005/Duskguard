"""Run with operator credentials. Only add contacts who agreed to receive alerts."""

import argparse, boto3

p = argparse.ArgumentParser()
p.add_argument("traveller")
p.add_argument("contacts", nargs="+")
p.add_argument("--stack", default="duskguard")
args = p.parse_args()
outputs = boto3.client("cloudformation").describe_stacks(StackName=args.stack)[
    "Stacks"
][0]["Outputs"]
pool = next(x["OutputValue"] for x in outputs if x["OutputKey"] == "PoolId")
idp = boto3.client("cognito-idp")
sns = boto3.client("sns")
params = dict(UserPoolId=pool, Username=args.traveller)
try:
    user = idp.admin_get_user(**params)
except idp.exceptions.UserNotFoundException:
    idp.admin_create_user(
        **params,
        UserAttributes=[dict(Name="email", Value=args.traveller)],
        DesiredDeliveryMediums=["EMAIL"]
    )
    user = idp.admin_get_user(**params)
sub = next(x["Value"] for x in user["UserAttributes"] if x["Name"] == "sub")
arn = sns.create_topic(Name=args.stack + "-" + sub)["TopicArn"]
for email in args.contacts:
    sns.subscribe(TopicArn=arn, Protocol="email", Endpoint=email)
print("Contacts must accept SNS confirmation. Manage subscriptions on", arn)
