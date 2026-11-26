import base64
import os
import ApiCodes


client = ApiCodes.AOAI_burcu

def getOpenAiSimpleFeedback(input_text):
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": input_text}]
    )
    return response.choices[0].message.content

def encode_image_to_base64(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")

def getOpenAIFeedbackWithImage(input_text, image_paths):
    content = [
        {
            "type": "text",
            "text": input_text
        }
    ]

    if image_paths is not None:
        for image_path in image_paths:
            if image_path is None:
                continue

            if not os.path.exists(image_path):
                print("image could not find:", image_path)
                continue

            base64_image = encode_image_to_base64(image_path)

            content.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{base64_image}"
                }
            })

    response = client.chat.completions.create(
        model = "gpt-4o",
        messages=[{"role": "user", "content": content}],
        response_format={"type": "json_object"},
        max_completion_tokens = 1200, # max_tokens=1200,
        temperature=0
    )
    

    return response.choices[0].message.content

