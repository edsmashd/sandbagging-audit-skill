#!/bin/sh
gcloud run deploy app --min-instances 1 --tag preview
